const express = require("express");

const scalesController= require("../../controllers/hardware_simulate/electronic_weight_scales")

const scalesRouter = express.Router();

const scalesRouterPaths = [
    {path:'/simulate/scales/health', method:'get', func:scalesController.health},
    {path:'/simulate/scales/reading', method:'get', func:scalesController.getReading},
    {path:'/simulate/scales/weight', method:'get', func:scalesController.getWeight},
    {path:'/simulate/scales/weight', method:'post', func:scalesController.setWeight}
]

scalesRouter.get('/simulate/scales/health', scalesController.health);
scalesRouter.get('/simulate/scales/reading', scalesController.getReading);
scalesRouter.get('/simulate/scales/weight', scalesController.getWeight);
scalesRouter.post('/simulate/scales/weight', scalesController.setWeight);

module.exports = scalesRouterPaths;
