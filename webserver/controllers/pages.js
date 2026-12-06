module.exports = {
  homeView: (req, res) => {
    res.render("home", { title: "🔋 Battery Bin Dashboard", page_name: "home" })
  },

  statusView: (req, res) => {
    res.render("status", { title: "🔋 Battery Bin Status", page_name: "status" })
  },

  helpView: (req, res) => {
    res.render("help", { title: "🔋 Battery Bin Help", page_name: "help" })
  },
}