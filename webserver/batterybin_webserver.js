const express = require("express");
const http = require("node:http");
const path = require("node:path");
const app = express();
const server = http.createServer(app);

const PORT = process.env.PORT || 3000;

app.set("views", path.join(__dirname, "views"));
app.set("view engine", "ejs");

app.use(express.json()) //Notice express.json middleware

// initialize local socket.io module
const sio = require('./controllers/socketio.js');
sio.init(server);

const pagesRouter = require("./routes/pages");
const { apiRouterPaths } = require("./routes/api")
const rpiRouterPaths = require("./routes/hardware_simulate/rpi_simulator")
const scalesRouterPaths = require("./routes/hardware_simulate/electronic_weight_scales")

function setRouterPaths(routerPaths) {
  routerPaths.forEach( item => {
    if(item.method == 'get') {
      app.get(item.path, item.func);
    }
    if(item.method == 'post') {
      app.post(item.path, item.func);
    }
  })

}

app.get("/health", (req, res) => {
  res.json({ status: "ok" });
});

app.get("/", (req, res) => {
  res.redirect("/status");
});

// Displays the HTML pages through the Express router.
setRouterPaths(apiRouterPaths)
// apiRouterPaths.forEach( apiItem => {
//   if(apiItem.method == 'get') {
//     app.get(apiItem.path, apiItem.func);
//   }
//   if(apiItem.method == 'post') {
//     app.post(apiItem.path, apiItem.func);
//   }
// })

setRouterPaths(rpiRouterPaths)
// rpiRouterPaths.forEach( rpiItem => {
//   if(rpiItem.method == 'get') {
//     app.get(rpiItem.path, rpiItem.func);
//   }
//   if(rpiItem.method == 'post') {
//     app.post(rpiItem.path, rpiItem.func);
//   }
// })

setRouterPaths(scalesRouterPaths)

// Serves /styles.css, /app.js, and other frontend assets.
app.use(express.static(path.join(__dirname, "public")));

// Displays the HTML pages through the Express router.
app.use("/", pagesRouter);

// Handles URLs that didn't match an asset, API endpoint, or page.
app.use((_req, res) => {
  res.status(404).sendFile(path.join(__dirname, "views", "404.html"));
});

// Listen for requests
const httpserver = server.listen(PORT, "0.0.0.0", () => {
  console.log(`Battery Bin Server ready: http://localhost:${PORT}`);
});

httpserver.on('error', (err) => {
  if (err.code === 'EADDRINUSE') {
    console.error(`Port ${PORT} is already in use`);
    process.exit(1); // Exit with error code
  } else if (err.code === 'EACCES') {
    console.error(`Permission denied to bind to port ${PORT}`);
    process.exit(1);
  }
});