import { describe, expect, it } from "vitest";
import { cleanKey, validateUpload } from "./upload-logic";

const file = (name, size = 1000) => ({ name, size });

describe("validateUpload", () => {
  it("accepts PDF, JPG, JPEG and PNG with a matching key", () => {
    const files = [file("a.pdf"), file("b.JPG"), file("c.jpeg"), file("d.png")];
    expect(validateUpload({ files, key: "b a d c", count: 4 })).toEqual([]);
  });
  it("rejects other types, big files and too many files", () => {
    expect(validateUpload({ files: [file("a.docx")], key: "A", count: 1 })[0]).toMatch(/only PDF, JPG and PNG/);
    expect(validateUpload({ files: [file("a.pdf", 21 * 1024 * 1024)], key: "A", count: 1 })[0]).toMatch(/20 MB/);
    const many = Array.from({ length: 31 }, (_, i) => file(`${i}.png`));
    expect(validateUpload({ files: many, key: "A", count: 1 }).join()).toMatch(/at most 30/);
  });
  it("checks the 50 MB total", () => {
    const files = [file("a.pdf", 19e6), file("b.pdf", 19e6), file("c.pdf", 19e6)];
    expect(validateUpload({ files, key: "A", count: 1 }).join()).toMatch(/50 MB in total/);
  });
  it("checks key length and letters", () => {
    expect(validateUpload({ files: [file("a.png")], key: "BAD", count: 4 })[0]).toMatch(/3 answers but the paper has 4/);
    expect(validateUpload({ files: [file("a.png")], key: "BAFC", count: 4 }).join()).toMatch(/only use A, B, C, D, E/);
  });
  it("needs a file", () => {
    expect(validateUpload({ files: [], key: "A", count: 1 })[0]).toMatch(/at least one file/);
  });
  it("cleans the key", () => expect(cleanKey(" b a\nd ")).toBe("BAD"));
});
