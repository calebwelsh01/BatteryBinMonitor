const io = require("./socketio.js").getIO();

let running = false;
let default_state = {
  status:"not_running",
  stages: [],
  message: "Waiting for the physical toggle.",
  error: false,
  drop_count:0,
  weight_grams:0.0
};

var isDemo=true

const wait = (/** @type {number | undefined} */ ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Send HX711 readings to Python listener, RealtimeSocket 
io.on("connection", (socket) => {
  socket.on("hx711_reading", (reading) => {
    // Send to other clients, such as the Python listener.
    socket.broadcast.emit("hx711_reading", reading);
  });

  socket.on("activate_cycle", (reading) => {
    // Send to other clients, such as the Python listener.
    socket.broadcast.emit("activate_cycle", reading);
  });
  
  // Receive update of status on socket.
  socket.on("update_status", (state) => {
    // Send out status to listening clients
    updateStatus(state)
  });

  // Receive update of status on socket.
  socket.on("get_status", () => {
    // Send out status to listening clients
    getStatus()
  });
});

function getStatus() {
  // console.log(`${new Date().toLocaleTimeString()}: getStatus`)

  io.emit("get_status", {status:"running"});
}


/**
 * @param {object} client_status
 * 
 */
function updateStatus(client_status) {
  // console.log(`${new Date().toLocaleTimeString()}: updateStatus ${JSON.stringify(client_status)}`)

  io.emit("status", client_status);
}

// Replace these three functions with your camera and upload implementation.
async function initializeCameras() {
    if (isDemo) {
      await wait(3000);
    } else {
      throw new Error("Connect your camera initialization code here.");
    }
}

async function captureBothCameras() {
  // Capture one image from each camera and return both image paths/data.
  if (isDemo) {
    await wait(3000)
  } else {
    throw new Error("Connect your two-camera capture code here.");
    // const images = isDemo ? null : await captureBothCameras();
  }
}

async function identifyBattery() {
  // Capture one image from each camera and return both image paths/data.
  if (isDemo) {
    await wait(3000)
  } else {
    throw new Error("Connect your OpenAI code here.");
  }
}

async function uploadImages() {
  // Upload both images to your site. Resolve only when the upload succeeds.
  if (isDemo) {
    await wait(3000)
  } else {
    throw new Error("Connect your image upload code here.");
  }
}

async function openShute() {
  // Open shute to drop battery into bin.
  if (isDemo) {
    await wait(2000)
  } else {
    throw new Error("Connect your Open Shute code here.");
  }
}

/**
 * @param {{ demo: boolean; }} demo
 */
async function runCycle(demo) {
  const isDemo = demo

  if (running) return;
  running = true;

  try {
    updateStatus("Starting", "Toggle detected. Starting the application.");
    await wait(500);

    updateStatus("Capturing", "Preparing the camera system.");
    await initializeCameras();

    updateStatus("Capturing", "Taking a snapshot with each camera.");
    await captureBothCameras();

    updateStatus("Identifying", "Identifying the object as battery.");
    await identifyBattery();

    updateStatus("Uploading", "Uploading images to database.");
    await uploadImages();

    updateStatus("Dropping", "Dropping Battery into Bin!");
    await openShute();

    updateStatus(
      "Complete",
      isDemo
        ? "Demo complete. No images were captured or uploaded."
        : "Both images were uploaded successfully."
    );
  } catch (error) {
    console.error(error);
    updateStatus(
      default_state.stage,
      `Could not complete the run: ${error.message}`,
      true
    );
  } finally {
    running = false;
  }
}


/* ****** TODO Clean Up ***** */
// Optional Raspberry Pi input. Set USE_GPIO=true to enable it.
// GPIO_PIN uses the BCM GPIO number, not the physical header pin number.
// if (process.env.USE_GPIO === "true") {
//   const { Gpio } = require("onoff");
//   const pin = Number(process.env.GPIO_PIN || 17);
//   const toggle = new Gpio(pin, "in", "rising", { debounceTimeout: 100 });

//   toggle.watch((error, value) => {
//     if (error) {
//       console.error("GPIO input error:", error);
//       return;
//     }

//     if (value === 1) runCycle({demo:true});
//   });

//   const shutdown = () => {
//     toggle.unexport();
//     process.exit(0);
//   };
//   process.on("SIGINT", shutdown);
//   process.on("SIGTERM", shutdown);
// }

module.exports = {
    running,
    runCycle,
    updateStatus,
    getStatus
}