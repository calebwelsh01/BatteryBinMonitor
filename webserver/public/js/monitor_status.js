
  const socket = io();

  const startStatus="Waiting for activation of Battery Identify"
  const startMessage="Waiting for the physical activation."
  const stages = [
    // 'active' 'skipped'   'denied'  'done'  
    //  0       1            2         3
    ["Starting","","","Started"],
    ["Capturing","Capturing skipped","Capture unsuccessful","Captured"],
    ["Identifying","Identifying skipped","Identify unsuccessful","Identified"],
    ["Uploading","Uploading skipped","Uploading unsuccessful","Uploaded"],
    ["Dropping","Dropping skipped","Dropping denied","Dropped"],
    ["Complete","","","Completed"],
    ["Reset","","","Reset"]
  ];
  const status_index = new Map();
  status_index.set('active',0)
  status_index.set('skipped',1)
  status_index.set('denied',2)
  status_index.set('done',3)

  const demoButtonEnabled = false

  const statusElement = document.getElementById("current-status");
  const messageElement = document.getElementById("status-message");
  const panel = document.getElementById("current-panel");
  const connection = document.getElementById("connection");
  const demoButton = document.getElementById("demo-button");
  demoButton.style.display = !demoButtonEnabled ? 'none':'inline'
  const resetButton = document.getElementById("reset-button");
  const updateStatusButton = document.getElementById("update-status-button");
  const activateButton = document.getElementById("activate-button");
  const stagesLog = document.getElementById("stages-log");
  const currentStatusImg = document.getElementById("current-status-img")
  const dropCountStat = document.getElementById("drop_count")
  const weightStat = document.getElementById("weight")

  const statusImages = new Map();
  statusImages.set("Starting", 
    {
      active:"/images/stage-start.png"
    }
  )
  statusImages.set("Capturing",
    {
      active:"/images/stage-weighing.gif",
      skipped:"/images/stage-weighing.gif",
      denied:"/images/stage-weighing.gif",
      done:"/images/stage-weighing.gif",
    }
  )
  statusImages.set("Identifying",
    {
      active:"/images/stage-identifying.gif",
      skipped:"/images/stage-identifying.gif",
      denied:"/images/stage-identifying.gif",
      done:"/images/stage-identifying.gif",
    }
  )
  statusImages.set("Uploading",
    {
      active:"/images/stage-upload.gif",
      skipped:"/images/stage-upload.gif",
      denied:"/images/stage-upload.gif",
      done:"/images/stage-upload.gif"
    }
  )
  statusImages.set("Dropping",
      {
        active:"/images/stage-drop.gif",
        skipped:"/images/stage-drop.gif",
        denied:"/images/stage-drop-denied.png",
        done:"/images/stage-drop.gif",
      }
    )
  statusImages.set("Complete",
    {
      active:"/images/stage-completed.gif",
      done:"/images/stage-completed.gif",
    }
  )

  socket.on("status", (batterybin_state) => {
    // console.log(`${new Date().toISOString()}: On Status ${batterybin_state}`)
    renderStatus(batterybin_state)
  });

  socket.on("connect", () => {
    // console.log(`${new Date().toISOString()}: Connected To Socket IO`)
    if(connection) {
      // connection.textContent = `Connected — waiting for status updates.`;
      // connection.className = ''
      // connection.classList.toggle('awaiting-status',true)
      resetStages()
      requestBatteryBinStatus()
    }
  });

  socket.on("disconnect", () => {
    // console.log(`${new Date().toISOString()}: Disconnected — trying to reconnect…`)

    if(connection != null) {
      connection.textContent = "Disconnected — trying to reconnect…";
      connection.className = ''
      connection.classList.toggle('disconnected',true)
    }
  });

  function addTask(message, maxItems = 50) {
    const log = document.querySelector("#stages-log");
    const item = document.createElement("li");
    const now = new Date();

    const timestamp = [
      now.getHours(),
      now.getMinutes(),
      now.getSeconds(),
    ]
      .map(value => String(value).padStart(2, "0"))
      .join(":") + `.${String(now.getMilliseconds()).padStart(3, "0")}`;

    const time = document.createElement("time");
    time.textContent = timestamp;

    item.append(time, `:\t${message}`);
    log.prepend(item);

    const limit = Math.max(0, Math.floor(maxItems));
    // console.log(`log.children.length: ${log.children.length} ${limit}`)
    while (log.children.length > limit) {
      log.lastElementChild.remove();
      // console.log(`loop log.children.length: ${log.children.length} ${limit}`)
    }

    log.scrollTop = 0;
  }

  function renderStatus(batterybin_state) {
    // console.log(`renderStatus: STATE: ${JSON.stringify(batterybin_state)}`)
    const activation = batterybin_state.activation
    const status = batterybin_state.status
    const message = batterybin_state.message
    const error = batterybin_state.error
    const stages_history = batterybin_state.stages
    const drop_count = batterybin_state.drop_count
    const weight_grams = batterybin_state.weight_grams
    // console.log(`renderStatus: STATE: status: ${JSON.stringify(status)} message: ${JSON.stringify(message)} error: ${JSON.stringify(error)}`)

    // For now assume that statuses with errors have a zero length stages_history
    // Handle update for stage
    if (stages_history.length > 0) {
      const state = stages_history.at(-1);
      // console.log(`renderStatus: STATE: ${JSON.stringify(state)}`)

      if(state.stage == "Reset") {
        resetStages()
        return
      }

      addTask(`${state.stage}:\t\t${state.message}`)

      const newStagesIndex = stages.findIndex(element => {
                                          return element[0].startsWith(state.stage)
                                        })    

      if(state.stage === stages[0][0]) resetStages()
      connection.textContent = `Connected — ${state.stage}`
      connection.className = ''
      connection.classList.toggle('run-cycle',true)

      const currentStageEl =  document.querySelector('.active') || document.querySelector('div.stage')
      const currentStageName = currentStageEl?.getAttribute('data-stage')

      /**
       * @type {number}
       */
      var currentStageIndex = 0
      if(currentStageName != undefined) {
          currentStageIndex = stages.findIndex(element => {
                                          return element[0] == currentStageName
                                        })    
                                                
          if(currentStageIndex == -1) currentStageIndex = 0
      }

      if (demoButton.style.display != 'none') {
        demoButton.disabled = state.stage != "Complete" && state.stage != "Awaiting";
      }
      resetButton.disabled = state.stage != "Complete" && state.stage != "Awaiting";

      if(currentStatusImg != null && statusImages.has(state.stage)) {
        currentStatusImg.setAttribute('src', statusImages.get(state.stage)[state.status])
      }

      if(statusElement) statusElement.textContent = state.stage || startStatus;
      if(messageElement) messageElement.textContent = state.message;
      if(panel) panel.classList.toggle("error", Boolean(error));
      if(stagesLog) stagesLog.classList.toggle("error", Boolean(error));

      // Remove the active stage
      const stagesElements=document.querySelectorAll(".stage")
      for (let index=currentStageIndex; index < newStagesIndex+1; index++) {
          const element = stagesElements[index]
          if(element) element.classList.toggle(
            "active",
            index === newStagesIndex && !state.error
          );
      }

      for (let i=0; i < newStagesIndex+1; i++ ) {
        const el=stagesElements[i]
        if (el) {
          const name = el.getAttribute('data-stage')
          const this_stage = stages_history.filter( item => item.stage == name)

          const latest = this_stage.at(-1);
          let this_status = latest == undefined ? "skipped" : latest.status
          this_status = this_status == "active" ? 'done':this_status
          el.classList.remove('active','skipped','denied','done')
          el.classList.add(this_status)

          const panelText=el.querySelector('strong')
          const matches = stages
            .map((value, index) => ({ value, index }))
            .filter(item => item.value[0] === name);
          const index = matches.at(-1)?.index
          if(panelText) panelText.textContent = stages[index][status_index.get(this_status)]
          panel?.classList.toggle('flash-remove-object', state.stage == 'Dropping' && this_status == 'denied')
        }
      }
    }

    if(dropCountStat) dropCountStat.textContent = "Dropped Batteries: " + drop_count
    if(activation == "scales") {
      if(weightStat) weightStat.textContent = "Current Weight: " + weight_grams.toFixed(1);
    } else {
      if(weightStat) weightStat.style.display = 'none'
    }

    if(status == "not_running") {
        addTask(`Awaiting:\t\t${message}`)
    }

    if(error) {
      if(connection) {
        connection.textContent = `Connected — ERROR: ${message}`
        connection.classList.toggle("error", Boolean(error && status != "awaiting"));
      }

      if(statusElement) statusElement.textContent = "Error with Battery Bin";
      if(messageElement) messageElement.textContent = message;
      if(panel) panel.classList.toggle("error", Boolean(error));
      if(stagesLog) stagesLog.classList.toggle("error", Boolean(error));
    }
  }

  function resetStages() {
    // console.log(`${new Date().toISOString()}: resetStages`)
    connection.textContent = `Connected — waiting for status updates.`;
    connection.className = ''
    connection.classList.toggle('awaiting-status',true)
    connection.classList.toggle("error", false);

    panel?.classList.toggle('flash-remove-object', false)
    panel?.classList.toggle('error', false)

    let index=0
    document.querySelectorAll(".stage").forEach((element) => {
      element.classList.remove('active','skipped','denied','done')
      const panelText=element.querySelector('strong')
      if(panelText) panelText.textContent = stages[index][0]
      index++
    });

    if(statusElement) statusElement.textContent = startStatus;
    if(messageElement) messageElement.textContent = startMessage;
    if(currentStatusImg) currentStatusImg.setAttribute('src', "/images/stage-waiting.gif")

    if(demoButton) if (demoButton.style.display != 'none') {
      demoButton.disabled = false
    }

    if(resetButton) resetButton.disabled = false
  }

  if(demoButton) if (demoButton.style.display != 'none') {
    demoButton.addEventListener("click", async () => {
      try {
        const response = await fetch("/api/demo/start", { method: "GET" });
        
        if (!response.ok) {
          throw new Error(`Demo request failed: ${response.status}`);
        }
      } catch (error) {
        console.error(error);
        connection.textContent = "Could not start the demo run.";
      }
    });
  }

  resetButton && resetButton.addEventListener("click", async () => {
    clearStagesLog()

    requestBatteryBinStatus()
  })

  updateStatusButton && updateStatusButton.addEventListener("click", async () => {
    try {
      const response = await fetch("/api/battery/identify/status", { method: "GET" });
      
      if (!response.ok) {
        throw new Error(`Request For Status failed: ${response.status}`);
      }
    } catch (error) {
      console.error(error);
    }  
  })

  activateButton && activateButton.addEventListener("click", async () => {
    try {
      const response = await fetch("/api/battery/identify", { method: "POST" });
      
      if (!response.ok) {
        throw new Error(`Activate Battery Identify request failed: ${response.status}`);
      }
    } catch (error) {
      console.error(error);
      // connection.textContent = "Could not start the demo run.";
    }

    alert("To Do: Add in code to trigger")

  })

  function requestBatteryBinStatus() {
    // console.log(`requestBatteryBinStatus()`)
    fetch("/api/battery/identify/status", { method: "GET" })
      .then((response) => {
      
      if (!response.ok) {
        throw new Error(`Request For Status failed: ${response.status}`);
      }
        return response.json();
      })
      .catch((error) => {
        console.error(error);
      });
  }

  function getBatteryBinConfig() {
    fetch("/api/config")
    .then((response) => {
      console.info(`Loading configuration...`)
      if (!response.ok) throw new Error("Could not load configuration");
      return response.json();
    })
    .then(({ demoMode }) => {
      demoButtonEnabled = demoMode
      demoButton.hidden = !demoButtonEnabled;
    })
    .catch((error) => {
      console.error(error);
    });
  }

  function clearStagesLog() {
    if(connection) connection.textContent = `Connected — waiting for status updates.`;

    if(stagesLog) {
      stagesLog.replaceChildren();
      stagesLog.scrollTop = 0;
    }
  }