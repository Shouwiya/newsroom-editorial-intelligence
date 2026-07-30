import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { proxy } from "@/proxy";

describe("authentication proxy", () => {
  it("keeps login reachable when a stale access cookie is present", () => {
    const request = new NextRequest("https://newsroom.example.test/login", {
      headers: {
        cookie: "gnn_access_token=expired-or-revoked"
      }
    });

    const response = proxy(request);

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
  });

  it("redirects a request without an access cookie to a safe login return path", () => {
    const request = new NextRequest(
      "https://newsroom.example.test/videos?sort=-views"
    );

    const response = proxy(request);

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe(
      "https://newsroom.example.test/login?next=%2Fvideos%3Fsort%3D-views"
    );
  });
});
