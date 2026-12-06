const path = require("node:path");
const { mkdir, readFile, writeFile } = require("node:fs/promises");

const projectRoot = path.join(__dirname, "..");
const sourceDir = path.join(projectRoot, "styles");
const outputDir = path.join(projectRoot, "public");
const outputFile = path.join(outputDir, "styles.css");

const cssFiles = [
  "base.css",
  "layout.css",
  "status.css"
];

async function buildCss() {
  const sections = await Promise.all(
    cssFiles.map(async (file) => {
      const content = await readFile(path.join(sourceDir, file), "utf8");
      return `/* ${file} */\n${content}`;
    })
  );

  await mkdir(outputDir, { recursive: true });
  await writeFile(outputFile, sections.join("\n\n"), "utf8");
  console.log(`Built ${path.relative(projectRoot, outputFile)}`);
}

buildCss().catch((error) => {
  console.error("Could not build CSS:", error);
  process.exitCode = 1;
});
