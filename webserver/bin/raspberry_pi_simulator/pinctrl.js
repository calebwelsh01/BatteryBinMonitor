#!/usr/bin/env node

const PORT = Number(3000)
const baseUrl = "http://127.0.0.1:" + PORT
// .replace(/\/$/, "");

function usage() {
  console.error(
    "Command to simulate `pinctrl` for Raspberry Pi.\n" +
    "It will communicate with the Raspberry Pi Simulator running on " + baseUrl + "\n" +
    "This command will not set any pins on this device.\n\n" +
    "Usage:\n" +
    "  pinctrl set <pin> [ip|op] [dh|dl] [pu|pd|pn]\n" +
    "  pinctrl lev <pin>\n" +
    "  pinctrl get <pin>"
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
  const [command, pinText, ...operations] = process.argv.slice(2);
  const pin = Number(pinText);

  if (!command || !Number.isInteger(pin)) usage();

  if (command === "set") {
    if (operations.length === 0) usage();

    const result = await request(`/simulate/rpi/gpio/${pin}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ operations }),
    });

    console.log(`GPIO ${result.pin}: level=${result.level}`);
    return;
  }

  if (command === "lev" && operations.length === 0) {
    const result = await request(`/simulate/rpi/gpio/${pin}/level`);
    console.log(result.level);
    return;
  }

  if (command === "get" && operations.length === 0) {
    const result = await request(`/simulate/rpi/gpio/${pin}`);
    console.log(
      `GPIO ${result.pin}: mode=${result.mode} level=${result.level} pull=${result.pull}`
    );
    return;
  }

  usage();
}

main().catch((error) => {
  console.error(`pinctrl: ${error.message}`);
  process.exit(1);
});
