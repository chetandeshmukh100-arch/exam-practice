import { describe, expect, it } from "vitest";
import { SERVER_DOWN, friendlyMessage } from "./errors";

describe("friendlyMessage", () => {
  it("uses the API's own message", () => {
    expect(friendlyMessage(401, { detail: "Wrong username or password" })).toBe("Wrong username or password");
  });
  it("joins validation errors", () => {
    const detail = [{ loc: ["body", "password"], msg: "too short" }];
    expect(friendlyMessage(422, { detail })).toBe("password: too short");
  });
  it("explains an empty 500 from the proxy as the server being down", () => {
    expect(friendlyMessage(500, null, "Internal Server Error")).toBe(SERVER_DOWN);
    expect(friendlyMessage(502, null, "Bad Gateway")).toBe(SERVER_DOWN);
  });
  it("falls back to the status text for other errors", () => {
    expect(friendlyMessage(404, null, "Not Found")).toBe("Not Found");
  });
});
