
// In-memory simulated GPIO state.
// Each pin starts as input, low, with no pull.
const pins = new Map();

function getPin(pinNumber) {
  if (!Number.isInteger(pinNumber) || pinNumber < 0 || pinNumber > 53) {
    return null;
  }

  if (!pins.has(pinNumber)) {
    pins.set(pinNumber, {
      mode: "ip",
      pull: "pn",
      level: 0,
    });
  }

  return pins.get(pinNumber);
}

module.exports = {
  health: (req, res) => {
    res.json({ status: "ok" });
  },

  getPinState: (req, res) => {
    const pinNumber = Number(req.params.pin);
    const state = getPin(pinNumber);

    console.log(`getPinState: ${pinNumber} ${JSON.stringify(state)}`)
    if (!state) {
      return res.status(400).json({ error: "Invalid GPIO pin number" });
    }

    res.json({ pin: pinNumber, ...state });
  },

  getPinLevel: (req, res) => {
    const pinNumber = Number(req.params.pin);
    const state = getPin(pinNumber);

    if (!state) {
      return res.status(400).json({ error: "Invalid GPIO pin number" });
    }

    res.json({ pin: pinNumber, level: state.level });
  },

  setPin: (req, res) => {
    const pinNumber = Number(req.params.pin);
    const state = getPin(pinNumber);

    if (!state) {
      return res.status(400).json({ error: "Invalid GPIO pin number" });
    }

    const { operations } = req.body;

    if (!Array.isArray(operations) || operations.length === 0) {
      return res.status(400).json({
        error: "Send a non-empty operations array",
      });
    }

    for (const operation of operations) {
      switch (operation) {
        case "ip":
        case "op":
          state.mode = operation;
          break;
        case "dh":
          state.level = 1;
          break;
        case "dl":
          state.level = 0;
          break;
        case "pu":
        case "pd":
        case "pn":
          state.pull = operation;
          break;
        default:
          return res.status(400).json({
            error: `Unsupported pinctrl operation: ${operation}`,
          });
      }
    }

    // console.info((new Date()).toISOString() + " :: Pin: " + pinNumber + " Mode: " + state.mode + " Pull: " + state.pull + " State: " + state.level + " ")
    res.json({ pin: pinNumber, ...state });
  }
}
