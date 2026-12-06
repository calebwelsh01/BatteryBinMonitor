import supabase_client from "./supabase_client.mjs"
import { runCycle, running, updateStatus, getStatus } from "./monitor_status.js";

const DEMO_MODE = process.env.DEMO_MODE === "true";

export function apiHome(req, res) {
  res.send('Welcome to Battery Bin REST API!');
}

// The simulated run endpoint is available only when DEMO_MODE=true.
export function apiConfig(req, res) {
  res.send({ demoMode: DEMO_MODE });
}

export function apiDemoStart(req, res) {
  if (!DEMO_MODE) return res.sendStatus(404);
  if (running) return res.status(409).json({ error: "A run is already in progress." });

  res.sendStatus(202);
  runCycle({demo:true});
}

export async function apiGetStatus(req,res) {
  getStatus()
  res.status(200).json({status:"ok"}) 
}

export async function apiActivateBatteryIdentify(req,res) {
  res.send({status:"To Do"})
}

// Expected format
// {
  // "activation": activation,
  // "status": status,
  // "stages": stage_history,
  // "message":message,
  // "error":error
  // "drop_count":drop_count,
  // "weight_grams":weight_grams
  // }
export async function apiUpdateStatus(req,res) {

  // console.log(`${new Date().toLocaleTimeString()}: apiUpdateStatus: `, JSON.stringify(req.body))

  const client_status = {
    activation: req.body.activation,  // Type of trigger used to activate run_cycle - button, scales
    status: req.body.status,  // Status of application
    stages: req.body.stages,  // History of run_cycle stages
    message: req.body.message,  // Message for Current Status Panel
    error: req.body.error,  // Error occurred - True or False
    drop_count: req.body.drop_count,  // Count of battery drops in bin
    weight_grams: req.body.weight_grams  // Weight of battery if scales used
  }

  // Send out on SocketIO
  updateStatus(client_status)

  // Acknowledge request
  res.status(200).json({status:"ok"}) 
}

export async function apiGetDbBatteryReadings(req, res) {
  if(supabase_client != undefined) {

    const { data, error } = await supabase_client
          .from("battery_readings")
          .select("*")
          .order("captured_at", { ascending: false });

    if (error) {
        res.sendStatus(500);
    }

    res.status(200).json({data:data})
  } else {
    const data = "Supabase Client disabled"
    res.status(200).json({data:data, error:true})
  }

}