const assert=require('assert'); let syncReady=false,syncAvailabilityWarning=false,previousSyncMessage=null,pendingSyncRequest=null; const pluginConfig={spoolman_url:'http://test'}; const spoolmanHostGranted=()=>true; const nodes={}; const document={getElementById:k=>nodes[k]??=( {style:{},textContent:''}),querySelectorAll:()=>[]};
        function updateSyncAvailability(status) {
            const configured = Boolean(pluginConfig.spoolman_url);
            const available = configured && status.spoolman_connection === "Connected" && spoolmanHostGranted(pluginConfig.spoolman_url);
            document.getElementById("filament-sync-section").hidden = !available;
            document.querySelectorAll(".spoolman-dependent").forEach(el => el.hidden = !available);
            document.getElementById("channel-layout-title").textContent = configured ? "Filament Channel Layout" : "Nozzle Slots Layout";
            const slots = status.mapped_slots || {};
            const laneCount = Number(status.afc_lane_count || 0);
            const orcaCount = Number(status.orca_slot_count || 0);
            syncReady = Boolean(pluginConfig.spoolman_url) && spoolmanHostGranted(pluginConfig.spoolman_url) &&
                status.spoolman_connection === "Connected" && status.status === "Connected" &&
                status.channel_mapping_status === "Matched by index" &&
                laneCount > 0 && laneCount === orcaCount &&
                Object.keys(slots).filter(k => /^E\d+$/.test(k)).length === laneCount;
            const button = document.getElementById("sync-now");
            const autoApplyControl = document.getElementById("auto-apply");
            autoApplyControl.disabled = !pluginConfig.spoolman_url;
            autoApplyControl.title = !pluginConfig.spoolman_url ? "Requires Spoolman" : "";
            button.textContent = "Sync All Channels";
            button.disabled = !syncReady || Boolean(pendingSyncRequest);
            if (!syncReady && !pendingSyncRequest) {
                const output = document.getElementById("sync-ui-status");
                if (!syncAvailabilityWarning) previousSyncMessage = [output.textContent, output.style.color];
                syncAvailabilityWarning = true;
                output.textContent = !pluginConfig.spoolman_url ?
                    "Nozzle Manager only: configure Spoolman in Settings to enable filament synchronization." :
                    "Synchronization unavailable until Spoolman and the active printer are connected and Orca/AFC channel counts match.";
                output.style.color = "#f5c56b";
            } else if (syncReady && syncAvailabilityWarning) {
                const output = document.getElementById("sync-ui-status");
                const message = previousSyncMessage || ["Ready to synchronize filament channels.", "#9bd1ff"];
                output.textContent = message[0];
                output.style.color = message[1];
                syncAvailabilityWarning = false;
                previousSyncMessage = null;
            }
        }

const good={status:'Connected',spoolman_connection:'Connected',channel_mapping_status:'Matched by index',afc_lane_count:1,orca_slot_count:1,mapped_slots:{E0:{}}}; const out=document.getElementById('sync-ui-status'); out.textContent='Sync succeeded'; out.style.color='green'; updateSyncAvailability({...good,status:'Connection Failed'}); assert(document.getElementById('sync-now').disabled); assert(out.textContent.includes('unavailable')); updateSyncAvailability(good); assert(!document.getElementById('sync-now').disabled); assert.equal(out.textContent,'Sync succeeded'); assert.equal(out.style.color,'green'); updateSyncAvailability(good); assert.equal(out.textContent,'Sync succeeded'); console.log('Reconnect test passed');