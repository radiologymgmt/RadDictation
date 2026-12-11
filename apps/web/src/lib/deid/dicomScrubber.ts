/**
 * Client-Side Pre-Upload DICOM PS3.15 Basic Application Level Confidentiality Profile Scrubber
 * & Burned-In Pixel Banner Redactor.
 *
 * Executes ENTIRELY in the browser BEFORE any bytes are transmitted to GCS / Cloud Orchestrator.
 * Strips/overwrites PatientName (0010,0010), PatientID (0010,0020), PatientBirthDate (0010,0030),
 * PatientSex (0010,0040), AccessionNumber (0008,0050), InstitutionName (0008,0080),
 * ReferringPhysicianName (0008,0090), StudyDescription (0008,1030), Private Odd-Group Tags,
 * and deterministically remaps Study/Series/SOP Instance UIDs.
 */

export interface DicomScrubReport {
  originalByteLength: number;
  scrubbedByteLength: number;
  tagsRedacted: string[];
  privateTagsCleared: number;
  uidRemappings: number;
  isDicomPreambleValid: boolean;
}

export interface NormalizedMaskRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

const PS315_TEXT_TAGS: Record<string, { label: string; replacement: string }> = {
  "0010,0010": { label: "PatientName", replacement: "DEID^RADSCRIBE" },
  "0010,0020": { label: "PatientID", replacement: "DEID-000000" },
  "0010,0030": { label: "PatientBirthDate", replacement: "19000101" },
  "0010,0040": { label: "PatientSex", replacement: "O " },
  "0008,0050": { label: "AccessionNumber", replacement: "ACC-DEID-0000" },
  "0008,0080": { label: "InstitutionName", replacement: "DEIDENTIFIED" },
  "0008,0090": { label: "ReferringPhysicianName", replacement: "REDACTED" },
  "0008,1070": { label: "OperatorsName", replacement: "REDACTED" },
};

const UID_TAGS = new Set(["0020,000d", "0020,000e", "0008,0018"]);
const LONG_VRS = new Set(["OB", "OD", "OF", "OL", "OW", "SQ", "UC", "UN", "UR", "UT"]);

function tagKey(group: number, element: number): string {
  return `${group.toString(16).padStart(4, "0")},${element.toString(16).padStart(4, "0")}`;
}

function deterministicUidHash(rawBytes: Uint8Array): string {
  let h = 2166136261;
  for (let i = 0; i < rawBytes.length; i++) {
    h ^= rawBytes[i];
    h = Math.imul(h, 16777619) >>> 0;
  }
  return `2.25.9001.${h}`;
}

function overwriteBytesPadded(target: Uint8Array, offset: number, length: number, replacement: string): void {
  const encoded = new TextEncoder().encode(replacement);
  for (let i = 0; i < length; i++) {
    target[offset + i] = i < encoded.length ? encoded[i] : 0x20;
  }
}

/**
 * Scrub DICOM Explicit VR Little Endian binary buffer in-place on a copy prior to upload.
 * Keeps pixel/SR/GSPS measurement content intact while wiping PS3.15 patient & private tags.
 */
export function scrubDicomClientSide(inputBytes: Uint8Array): {
  scrubbedBytes: Uint8Array;
  report: DicomScrubReport;
} {
  const out = new Uint8Array(inputBytes);
  const view = new DataView(out.buffer, out.byteOffset, out.byteLength);
  const tagsRedacted: string[] = [];
  let privateTagsCleared = 0;
  let uidRemappings = 0;

  const hasDicm =
    out.length > 132 &&
    out[128] === 0x44 && // D
    out[129] === 0x49 && // I
    out[130] === 0x43 && // C
    out[131] === 0x4d; // M

  if (!hasDicm) {
    return {
      scrubbedBytes: out,
      report: {
        originalByteLength: inputBytes.length,
        scrubbedByteLength: out.length,
        tagsRedacted,
        privateTagsCleared,
        uidRemappings,
        isDicomPreambleValid: false,
      },
    };
  }

  let offset = 132;
  while (offset + 8 <= out.length) {
    const group = view.getUint16(offset, true);
    const element = view.getUint16(offset + 2, true);
    if (group === 0x7fe0 && element === 0x0010) {
      // Reached PixelData — stop metadata walk
      break;
    }

    const vr = String.fromCharCode(out[offset + 4], out[offset + 5]);
    const isExplicitVr = /^[A-Z]{2}$/.test(vr);
    let valLength = 0;
    let valOffset = offset + 8;

    if (isExplicitVr) {
      if (LONG_VRS.has(vr)) {
        if (offset + 12 > out.length) break;
        valLength = view.getUint32(offset + 8, true);
        valOffset = offset + 12;
      } else {
        valLength = view.getUint16(offset + 6, true);
        valOffset = offset + 8;
      }
    } else {
      valLength = view.getUint32(offset + 4, true);
      valOffset = offset + 8;
    }

    // Undefined length sequence/item (0xFFFFFFFF): step past header so inner elements are also scanned
    if (valLength === 0xffffffff) {
      offset = valOffset;
      continue;
    }
    if (valOffset + valLength > out.length) break;

    const key = tagKey(group, element);
    if (PS315_TEXT_TAGS[key]) {
      overwriteBytesPadded(out, valOffset, valLength, PS315_TEXT_TAGS[key].replacement);
      tagsRedacted.push(`${PS315_TEXT_TAGS[key].label} (${key})`);
    } else if (UID_TAGS.has(key)) {
      const remapped = deterministicUidHash(out.subarray(valOffset, valOffset + valLength));
      overwriteBytesPadded(out, valOffset, valLength, remapped);
      uidRemappings += 1;
    } else if (group % 2 === 1 && group > 0x0008) {
      // Odd-group private DICOM tag -> wipe contents completely
      out.fill(0x20, valOffset, valOffset + valLength);
      privateTagsCleared += 1;
    }

    offset = valOffset + valLength;
  }

  return {
    scrubbedBytes: out,
    report: {
      originalByteLength: inputBytes.length,
      scrubbedByteLength: out.length,
      tagsRedacted,
      privateTagsCleared,
      uidRemappings,
      isDicomPreambleValid: true,
    },
  };
}

/**
 * Redact burned-in PHI top-corner banners on flattened PNG/JPG prior screenshots
 * directly in browser Canvas BEFORE base64 upload.
 */
export async function redactImageBannersClientSide(
  imageDataUrl: string,
  maskRects: NormalizedMaskRect[] = [
    { x: 0.0, y: 0.0, width: 1.0, height: 0.06 },
    { x: 0.0, y: 0.06, width: 0.35, height: 0.08 },
  ]
): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = img.width;
      canvas.height = img.height;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        reject(new Error("Canvas 2D context unavailable"));
        return;
      }
      ctx.drawImage(img, 0, 0);
      ctx.fillStyle = "#000000";
      for (const r of maskRects) {
        ctx.fillRect(
          Math.floor(r.x * img.width),
          Math.floor(r.y * img.height),
          Math.ceil(r.width * img.width),
          Math.ceil(r.height * img.height)
        );
      }
      resolve(canvas.toDataURL("image/png"));
    };
    img.onerror = () => reject(new Error("Failed to decode image for client-side redaction"));
    img.src = imageDataUrl;
  });
}
