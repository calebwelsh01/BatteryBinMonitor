const express = require("express");

const rpiController= require("../../controllers/hardware_simulate/rpi_simulator")

const rpiRouter = express.Router();

const rpiRouterPaths = [
    {path:'/simulate/rpi/health', method:'get', func:rpiController.health},
    {path:'/simulate/rpi/gpio/:pin', method:'get', func:rpiController.getPinState},
    {path:'/simulate/rpi/gpio/:pin/level', method:'get', func:rpiController.getPinLevel},
    {path:'/simulate/rpi/gpio/:pin', method:'post', func:rpiController.setPin}
]

rpiRouter.get('/simulate/rpi/health', rpiController.health);
rpiRouter.get('/simulate/rpi/gpio/:pin', rpiController.getPinState);
rpiRouter.get('/simulate/rpi/gpio/:pin/level', rpiController.getPinLevel);
rpiRouter.post('/simulate/rpi/gpio/:pin', rpiController.setPin);

module.exports = rpiRouterPaths;
