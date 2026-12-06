/*** Simulator for Electronic Weight Scales */

class ElectronicWeightScalesSimulator {
  static WEIGHT_CONVERSION_FACTOR = 150.0;
  static ZERO_WEIGHT_READING = 150961;

  constructor() {
    this.current_reading = ElectronicWeightScalesSimulator.ZERO_WEIGHT_READING
  }

  getReading() {
    return this.current_reading
  }

  setWeight(weight_grams) {
    this.current_reading=ElectronicWeightScalesSimulator.ZERO_WEIGHT_READING - (weight_grams * ElectronicWeightScalesSimulator.WEIGHT_CONVERSION_FACTOR)
  }

  getWeight() {
    return Math.abs(ElectronicWeightScalesSimulator.ZERO_WEIGHT_READING - this.current_reading) / ElectronicWeightScalesSimulator.WEIGHT_CONVERSION_FACTOR
  }

}

const scalesSimulator = new ElectronicWeightScalesSimulator()

module.exports = {
  health: (req, res) => {
    res.json({ status: "ok" });
  },

  getReading: (req, res) => {
    const reading = scalesSimulator.getReading();
    // console.log(`getReading: ${reading}`)

    res.json({ reading: reading });
  },

  getWeight: (req, res) => {
    const weight_grams = scalesSimulator.getWeight();
    console.log(`getWeight: ${weight_grams}`)

    res.json({ weight_grams: weight_grams });
  },

  setWeight: (req, res) => {
    const { weight_grams } = req.body;
    // console.log(`setWeight weight_grams: ${JSON.stringify(weight_grams)}`)
    scalesSimulator.setWeight(weight_grams)

    res.json({ reading : scalesSimulator.getReading() });
  }
}
