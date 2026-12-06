#!/usr/bin/env node

const PORT = Number(3000)
const baseUrl = "http://127.0.0.1:" + PORT
// .replace(/\/$/, "");

const command_name="electronic_weight_scales_simulator"

function usage() {
  console.error(
    "Command to interact with Electronic Weight Scales Simulator.\n" +
    "It will communicate with the Electronic Weight Scales Simulator running on " + baseUrl + "\n\n" +
    "Usage:\n" +
    "   " + command_name + " set <weight_grams>\n" +
    "   " + command_name + " get weight\n" +
    "   " + command_name + " get reading"
  );
  process.exit(2);
}

async function request(path, options) {
  let response;

  try {
    response = await fetch(`${baseUrl}${path}`, options);
  } catch {
    throw new Error(`Could not connect to simulator at ${baseUrl}`);
  }

  const body = await response.json();

  if (!response.ok) {
    throw new Error(body.error || `Request failed (${response.status})`);
  }

  return body;
}

async function main() {
  const [command, ...operations] = process.argv.slice(2);

  if (!command ) usage();
  const [item] = operations.slice()

  if (command === "set") {
    if (operations.length === 0) usage();

    const result = await request(`/simulate/scales/weight`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ "weight_grams": item }),
    });

    console.log(`${result.reading}`);
    return;
  }

  if (command === "get") {
    if (operations.length === 0) usage();

    if(item == "weight") {
      const result = await request(`/simulate/scales/weight`);
      console.log(
        // `Get Weight: ${result.weight_grams}`
        `${result.weight_grams}`
      );
    }

    if(item == "reading") {
      const result = await request(`/simulate/scales/reading`);
      console.log(
        // `Get Reading: ${result.reading}`
        `${result.reading}`
      );
    }

    return;
  }

  usage();
}

main().catch((error) => {
  console.error(`${command_name}: ${error.message}`);
  process.exit(1);
});
