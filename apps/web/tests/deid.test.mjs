import assert from "node:assert/strict";
import test from "node:test";
import { scrubDicomClientSide } from "../src/lib/deid/dicomScrubber.ts";

function buildSyntheticDicomWithPhi() {
  const elements = [
    // (0010,0010) PN PatientName
    { g: 0x0010, e: 0x0010, vr: "PN", val: "DOE^JANE^SECRET " },
    // (0010,0020) LO PatientID
    { g: 0x0010, e: 0x0020, vr: "LO", val: "MRN-88442211" },
    // (0010,0030) DA PatientBirthDate
    { g: 0x0010, e: 0x0030, vr: "DA", val: "19740519" },
    // (0008,0050) SH AccessionNumber
    { g: 0x0008, e: 0x0050, vr: "SH", val: "ACC-99887766" },
    // (0020,000D) UI StudyInstanceUID
    { g: 0x0020, e: 0x000d, vr: "UI", val: "1.2.840.113619.2.55.3.123456" },
    // Odd-group private tag (0009,0010)
    { g: 0x0009, e: 0x0010, vr: "LO", val: "PRIVATE_VENDOR_PHI" },
  ];

  const enc = new TextEncoder();
  const chunks = [];
  const header = new Uint8Array(132);
  header.set(enc.encode("DICM"), 128);
  chunks.push(header);

  for (const el of elements) {
    const rawVal = enc.encode(el.val.length % 2 === 0 ? el.val : el.val + " ");
    const buf = new Uint8Array(8 + rawVal.length);
    const dv = new DataView(buf.buffer);
    dv.setUint16(0, el.g, true);
    dv.setUint16(2, el.e, true);
    buf[4] = el.vr.charCodeAt(0);
    buf[5] = el.vr.charCodeAt(1);
    dv.setUint16(6, rawVal.length, true);
    buf.set(rawVal, 8);
    chunks.push(buf);
  }

  const total = chunks.reduce((s, c) => s + c.length, 0);
  const full = new Uint8Array(total);
  let pos = 0;
  for (const c of chunks) {
    full.set(c, pos);
    pos += c.length;
  }
  return full;
}

test("Client-side DICOM PS3.15 scrubber wipes PHI, private tags, and remaps UIDs before upload", () => {
  const raw = buildSyntheticDicomWithPhi();
  const { scrubbedBytes, report } = scrubDicomClientSide(raw);
  const asAscii = new TextDecoder("latin1").decode(scrubbedBytes);

  assert.equal(report.isDicomPreambleValid, true);
  assert.ok(report.tagsRedacted.length >= 4, "Expected PatientName, PatientID, DOB, AccessionNumber redacted");
  assert.equal(report.privateTagsCleared, 1);
  assert.equal(report.uidRemappings, 1);

  assert.equal(asAscii.includes("DOE^JANE"), false, "PatientName leaked!");
  assert.equal(asAscii.includes("MRN-88442211"), false, "PatientID leaked!");
  assert.equal(asAscii.includes("19740519"), false, "DOB leaked!");
  assert.equal(asAscii.includes("ACC-99887766"), false, "AccessionNumber leaked!");
  assert.equal(asAscii.includes("PRIVATE_VENDOR_PHI"), false, "Private tag PHI leaked!");
  assert.equal(asAscii.includes("1.2.840.113619.2.55.3.123456"), false, "Original StudyInstanceUID leaked!");
  assert.ok(asAscii.includes("2.25.9001."), "Expected deterministic remapped UID");
});
