import assert from "node:assert/strict";
import test from "node:test";
import { isPrivatePath, scanText } from "./security-scan.mjs";

test("findings identify locations without returning supplied secret values", () => {
  const value = "sb_secret_" + "x".repeat(40);
  const findings = scanText(`public text\n${value}`);
  assert.deepEqual(findings, [{ label: "Supabase secret", line: 2 }]);
  assert.ok(!JSON.stringify(findings).includes(value));
});

test("public keys and documented URL placeholders are not secret findings", () => {
  assert.deepEqual(scanText("sb_publishable_" + "x".repeat(40)), []);
  assert.deepEqual(scanText("redis://user:password@localhost"), []);
});

test("the documented probe sentinel is allowed, but a weak production password is still flagged", () => {
  assert.deepEqual(
    scanText("postgresql://private:" + "do-not-expose@example/database"),
    [],
  );
  assert.equal(
    scanText("redis://user:" + "password@production.example.com")[0].label,
    "URL credential",
  );
});

test("authenticated and service JWTs are secrets while the anon browser key is public", () => {
  function token(role) {
    return [
      Buffer.from('{"alg":"HS256"}').toString("base64url"),
      Buffer.from(JSON.stringify({ role, sub: "test-subject" })).toString(
        "base64url",
      ),
      "x".repeat(20),
    ].join(".");
  }
  assert.equal(scanText(token("authenticated"))[0].label, "Bearer JWT");
  assert.equal(scanText(token("service_role"))[0].label, "Bearer JWT");
  assert.deepEqual(scanText(token("anon")), []);
});

test("refuses real environment paths and private artifacts even when force added", () => {
  for (const name of [
    "infra/.env.local",
    "exports/auth.dump",
    "another/.ssh/identity",
    "private-data/payload.json",
    "cert.pfx",
  ]) {
    assert.ok(isPrivatePath(name));
  }
  assert.ok(!isPrivatePath(".env.example"));
  assert.ok(!isPrivatePath("docs/INSTALLATION_AND_USER_GUIDE.md"));
});

test("identifies common provider credentials and deployment metadata", () => {
  const samples = [
    ["ghp_" + "x".repeat(36), "GitHub token"],
    ["tskey-auth-" + "x".repeat(24), "Tailscale key"],
    ["smtps://mailer:" + "fixture-only@smtp.example.test", "URL credential"],
    ["demo.tail" + "a1b2c3.ts.net", "Private Tailscale hostname"],
    ["C:/Users/" + "example-user/private", "Personal filesystem path"],
  ];
  for (const [value, label] of samples) {
    assert.deepEqual(scanText(value), [{ label, line: 1 }]);
  }
});
