import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));

export function isPrivatePath(name) {
  const parts = name.toLowerCase().split("/");
  const basename = parts.at(-1);
  return (
    parts.some((part) =>
      [".aws", ".ssh", ".cache", ".tools", "backups", "private-data"].includes(part),
    ) ||
    (basename !== ".env.example" && /^\.env(?:\.|$)/.test(basename)) ||
    /^(?:credentials|secrets)\.json$|\.(?:pem|key|p12|pfx|dump|bak|sqlite3?|db|tgz|tar|zip|7z)$/.test(
      basename,
    )
  );
}

export function scanText(content) {
  const findings = [];
  const patterns = [
    ["Supabase secret", /sb_secret_[A-Za-z0-9_-]{20,}/g],
    ["Provider secret", /\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}/g],
    ["GitHub token", /\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b/g],
    ["Tailscale key", /\btskey-[A-Za-z0-9_-]{16,}\b/g],
    ["Cloud credential", /\b(?:(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{35})\b/g],
    ["Private key", /-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----/g],
    ["Private Tailscale hostname", /\b[a-z0-9.-]+\.tail[0-9a-f]+\.ts\.net\b/gi],
    ["Personal filesystem path", /\b[A-Z]:[\\/]+Users[\\/]+[A-Za-z0-9._-]+[\\/]/gi],
    [
      "URL credential",
      /(?:postgres(?:ql)?(?:\+psycopg)?|rediss?|smtps?|https?):\/\/[^\s/:"']*:([^\s@"']+)@([A-Za-z0-9.:[\]_-]+)/gi,
    ],
  ];
  for (const [label, pattern] of patterns) {
    for (const match of content.matchAll(pattern)) {
      if (label === "URL credential") {
        const localExample =
          /^(?:localhost|127\.0\.0\.1|example|[^:]+\.test)(?::\d+)?$/i.test(
            match[2],
          );
        if (
          localExample &&
          /^(?:password|changeme|example|<[^>]+>|\$\{[^}]+\})$/i.test(match[1])
        )
          continue;
        // Existing readiness test intentionally embeds this fictional redaction sentinel.
        if (
          match[0] === "postgresql://private:" + "do-not-expose@example" ||
          match[0] === "https://user:" + "secret@remote.invalid"
        )
          continue;
      }
      findings.push({
        label,
        line: content.slice(0, match.index).split("\n").length,
      });
    }
  }
  for (const match of content.matchAll(
    /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g,
  )) {
    try {
      const claims = JSON.parse(
        Buffer.from(match[0].split(".")[1], "base64url").toString("utf8"),
      );
      if (claims.role === "anon") continue; // Legacy public browser key.
      findings.push({
        label: "Bearer JWT",
        line: content.slice(0, match.index).split("\n").length,
      });
    } catch {
      /* Non-JWT text is not a credential finding. */
    }
  }
  return findings;
}

function git(args) {
  return execFileSync("git", args, {
    cwd: root,
    windowsHide: true,
    maxBuffer: 64 * 1024 * 1024,
  });
}

function paths(args) {
  return new Set(git(args).toString().split("\0").filter(Boolean));
}

function displayPath(name) {
  return scanText(name).length ? "[redacted path]" : JSON.stringify(name);
}

function main() {
  const staged = process.argv.includes("--staged");
  const tracked = paths(
    staged
      ? ["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z", "--"]
      : ["ls-files", "-z", "--cached", "--others", "--exclude-standard"],
  );
  const findings = [];
  for (const name of tracked) {
    const file = displayPath(name);
    if (isPrivatePath(name) || file === "[redacted path]") {
      findings.push({ file, label: "Private file path", line: 1 });
      continue;
    }
    let bytes;
    try {
      bytes = staged ? git(["show", ":" + name]) : readFileSync(path.join(root, name));
    } catch (error) {
      if (staged || error?.code !== "ENOENT")
        findings.push({ file, label: "Unreadable file", line: 1 });
      continue;
    }
    if (bytes.includes(0)) continue;
    for (const finding of scanText(bytes.toString("utf8")))
      findings.push({ file, ...finding });
  }
  if (process.argv.includes("--history")) {
    for (const name of paths(["log", "--all", "--no-renames", "--name-only", "--format=", "-z"])) {
      if (isPrivatePath(name) || scanText(name).length)
        findings.push({ file: displayPath(name), label: "Private file path in Git history", line: 1 });
    }
    const history = git(["log", "--all", "--format=", "--no-ext-diff", "-p", "--", "."]).toString();
    for (const finding of scanText(history))
      findings.push({ file: "Git history (patch)", ...finding });
  }
  for (const finding of findings)
    process.stderr.write(`${finding.file}:${finding.line}: ${finding.label}\n`);
  process.stdout.write(
    `Security scan: ${new Set(tracked).size} files${process.argv.includes("--history") ? " and Git history" : ""}; ${findings.length} findings. Values are never printed.\n`,
  );
  process.exitCode = findings.length ? 1 : 0;
}

if (
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  try {
    main();
  } catch {
    process.stderr.write(
      "Security scan could not complete. No captured output or values are printed.\n",
    );
    process.exitCode = 2;
  }
}
