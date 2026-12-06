const express = require("express");
const apiRouter = express.Router();
const apiController= require("../controllers/api")

const apiRouterPaths=[
    {path:'/api', method:'get', func:apiController.apiHome},
    {path:'/api/config', method:'get', func:apiController.apiConfig},
    {path:'/api/demo/start', method:'get', func:apiController.apiDemoStart},
    {path:'/api/battery/readings', method:'get', func:apiController.apiGetDbBatteryReadings},
    {path:'/api/battery/identify', method:'post', func:apiController.apiActivateBatteryIdentify},
    {path:'/api/battery/identify/status', method:'post', func:apiController.apiUpdateStatus},
    {path:'/api/battery/identify/status', method:'get', func:apiController.apiGetStatus},
]

apiRouterPaths.forEach(item => {
    if(item.method == 'get') {
        apiRouter.get(item.path, item.func)
    }
    if(item.method == 'post') {
        apiRouter.post(item.path, item.func)
    }
})

module.exports = {
    apiRouterPaths,
    apiRouter
}
