// Compiles the three NIKA contracts with tolk-js into build/NAME.json: the code as base64 BoC and its hash.
import { runTolkCompiler, getTolkCompilerVersion } from "@ton/tolk-js";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
export const CONTRACTS = ["NikaMinter", "JettonWallet", "ClaimRecord"];

export async function build() {
  mkdirSync(join(HERE, "build"), { recursive: true });
  const out = {};
  for (const name of CONTRACTS) {
    const r = await runTolkCompiler({
      entrypointFileName: name + ".tolk",
      fsReadCallback: (path) => readFileSync(join(HERE, "tolk", path), "utf-8"),
    });
    if (r.status !== "ok") throw new Error(name + ": " + r.message);
    out[name] = { codeBoc64: r.codeBoc64, codeHashHex: r.codeHashHex, tolkVersion: r.tolkVersion };
    writeFileSync(join(HERE, "build", name + ".json"), JSON.stringify(out[name], null, 1));
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const out = await build();
  console.log("tolk", await getTolkCompilerVersion());
  for (const [name, c] of Object.entries(out)) console.log(name, c.codeHashHex);
}
