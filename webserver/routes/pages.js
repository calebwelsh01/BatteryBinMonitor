const express = require("express");
// const path = require("node:path");

const pageController= require("../controllers/pages")

const router = express.Router();

router.get('/home', pageController.homeView);
router.get('/status', pageController.statusView);
router.get('/help', pageController.helpView);

module.exports = router;
