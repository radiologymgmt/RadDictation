/**
 * WebHID controller for radiology dictation microphones and USB foot pedals:
 * - Philips SpeechMike (0x0911)
 * - Nuance PowerMic (0x0554)
 * - VEC Infinity Foot Pedal (0x05f3)
 */

interface HidDeviceLike {
  opened: boolean;
  productName?: string;
  open: () => Promise<void>;
  close: () => Promise<void>;
  addEventListener: (ev: string, fn: (e: { data: DataView }) => void) => void;
}

interface NavigatorWithHid {
  hid?: {
    requestDevice: (opts: { filters: Array<{ vendorId?: number }> }) => Promise<HidDeviceLike[]>;
  };
}

export interface HardwareCallbacks {
  onToggleMic: () => void;
  onUndo: () => void;
  onDraftImpression: () => void;
  onCopyReport: () => void;
  onDeviceChange: (deviceName: string | null) => void;
  onError: (msg: string) => void;
}

export class ClinicalHardwareController {
  private device: HidDeviceLike | null = null;
  private lastMask = 0;

  constructor(private readonly cb: HardwareCallbacks) {}

  static isSupported(): boolean {
    return typeof navigator !== "undefined" && Boolean((navigator as unknown as NavigatorWithHid).hid);
  }

  async connectHidDevice(): Promise<void> {
    const hid = (navigator as unknown as NavigatorWithHid).hid;
    if (!hid) {
      this.cb.onError("WebHID is not supported in this browser (use Chrome/Edge).");
      return;
    }
    try {
      const devices = await hid.requestDevice({
        filters: [{ vendorId: 0x0911 }, { vendorId: 0x0554 }, { vendorId: 0x05f3 }, {}],
      });
      if (!devices.length) return;
      const dev = devices[0];
      if (!dev.opened) await dev.open();
      this.device = dev;
      this.cb.onDeviceChange(dev.productName || "USB Dictation Controller");

      dev.addEventListener("inputreport", (ev) => {
        if (!ev.data || ev.data.byteLength === 0) return;
        const mask = ev.data.getUint8(0);
        const pressed = mask & ~this.lastMask;
        this.lastMask = mask;
        if (pressed & 0x01) this.cb.onToggleMic();
        else if (pressed & 0x02) this.cb.onUndo();
        else if (pressed & 0x04) this.cb.onDraftImpression();
        else if (pressed & 0x08) this.cb.onCopyReport();
      });
    } catch (err) {
      this.cb.onError(err instanceof Error ? err.message : "Failed to connect USB HID device");
    }
  }

  async disconnect(): Promise<void> {
    if (this.device) {
      try {
        await this.device.close();
      } catch {
        // ignore
      }
      this.device = null;
      this.cb.onDeviceChange(null);
    }
  }
}
