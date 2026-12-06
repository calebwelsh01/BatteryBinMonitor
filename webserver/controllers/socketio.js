const { Server } = require("socket.io");

/**
 * @type {Server<import("socket.io").DefaultEventsMap, import("socket.io").DefaultEventsMap, import("socket.io").DefaultEventsMap, any>}
 */
let io;

module.exports = {
   init: function(/** @type {Partial<import("socket.io").ServerOptions> | undefined} */ server) {
       io = new Server(server);
       return io;
   },
   getIO: function() {
       if (!io) {
          throw new Error("Can't get io instance before calling .init()");
       }
       return io;
   }
}