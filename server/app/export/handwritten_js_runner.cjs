const fs = require("fs");
const path = require("path");
const handwritten = require(path.resolve(__dirname, "../../../client/node_modules/handwritten.js"));

async function main() {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  const payload = JSON.parse(Buffer.concat(chunks).toString("utf8"));
  const options = {
    outputType: "png/buf",
    ruled: Boolean(payload.ruled),
  };
  if (payload.inkColor) options.inkColor = payload.inkColor;
  const converted = await handwritten(payload.text, options);
  fs.mkdirSync(payload.outputDir, { recursive: true });
  converted.forEach((buffer, index) => {
    fs.writeFileSync(path.join(payload.outputDir, `page-${index + 1}.png`), buffer);
  });
  process.stdout.write(JSON.stringify({ pages: converted.length }));
}

main().catch((error) => {
  process.stderr.write(error && error.stack ? error.stack : String(error));
  process.exit(1);
});
