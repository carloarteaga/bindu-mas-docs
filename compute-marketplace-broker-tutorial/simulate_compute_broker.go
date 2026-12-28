// Profile: ai-safe
// QuotaGuard Linux & NVIDIA GPU Compute Telemetry Simulator & Fault Injector
// Written in Go for Compute Marketplace Broker
// Streams schema-compliant ComputeNodeTelemetry envelopes to Bindu ingress (bindu/in).

package main

import (
	"crypto/tls"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math/rand"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"

	mqtt "github.com/eclipse/paho.mqtt.golang"
)

type GPUHardwareState struct {
	GPUIndex                int     `json:"gpu_index"`
	Model                   string  `json:"model"`
	UtilizationGPUPct       float64 `json:"utilization_gpu_pct"`
	UtilizationMemoryPct    float64 `json:"utilization_memory_pct"`
	TemperatureGPUC         float64 `json:"temperature_gpu_c"`
	TemperatureMemoryC      float64 `json:"temperature_memory_c"`
	PowerDrawWatts          float64 `json:"power_draw_watts"`
	PowerLimitWatts         float64 `json:"power_limit_watts"`
	PCIeLinkGen             int     `json:"pcie_link_gen"`
	PCIeLinkWidth           int     `json:"pcie_link_width"`
	ECCSingleBitErrors      int     `json:"ecc_single_bit_errors"`
	ECCDoubleBitErrors      int     `json:"ecc_double_bit_errors"`
	ThermalThrottlingActive bool    `json:"thermal_throttling_active"`
	PowerThrottlingActive   bool    `json:"power_throttling_active"`
	XidLastError            int     `json:"xid_last_error_code"`
}

type ComputeNodeTelemetryFields struct {
	NodeID                    string             `json:"node_id"`
	ClusterID                 string             `json:"cluster_id"`
	Timestamp                 string             `json:"timestamp"`
	CPUUtilizationPct         float64            `json:"cpu_utilization_pct"`
	CPUStealPct               float64            `json:"cpu_steal_pct"`
	MemoryUsedGB              float64            `json:"memory_used_gb"`
	MemoryTotalGB             float64            `json:"memory_total_gb"`
	MemoryPressurePSISome10s  float64            `json:"memory_pressure_psi_some_10s"`
	NVMeReadLatencyMS         float64            `json:"nvme_read_latency_ms"`
	NVMeWriteLatencyMS        float64            `json:"nvme_write_latency_ms"`
	NVMeQueueDepth            int                `json:"nvme_queue_depth"`
	PCIeNICLinkSpeedGbps      float64            `json:"pcie_nic_link_speed_gbps"`
	PCIeNICRXDropCount        int                `json:"pcie_nic_rx_drop_count"`
	GPUs                      []GPUHardwareState `json:"gpus"`
	KernelVersion             string             `json:"kernel_version"`
	DriverVersion             string             `json:"driver_version"`
	Status                    string             `json:"status"`
}

type BinduMessageEnvelope struct {
	Type     string `json:"$type"`
	ID       string `json:"$id"`
	When     string `json:"$when"`
	Group    string `json:"$group"`
	Producer string `json:"$producer"`
	User     string `json:"$user"`
	NodeDest string `json:"$node-dest"`
	Fields   any    `json:"fields"`
}

func main() {
	nodeID := flag.String("node", "h100-node-042", "Compute node ID")
	clusterID := flag.String("cluster", "us-east-gpu-h100-a", "Datacenter cluster zone")
	faultMode := flag.String("fault", "", "Fault injection scenario: thermal | ecc | nvme | pcie | steal")
	count := flag.Int("count", 1, "Number of samples to emit")
	interval := flag.Duration("interval", 1*time.Second, "Interval between samples")
	brokerURL := flag.String("broker", "", "MQTT broker URL (e.g. ws://127.0.0.1:39444 or tcp://127.0.0.1:1883)")
	rootURL := flag.String("root-url", "http://127.0.0.1:8080", "Root HTTP base URL")
	authCreds := flag.String("auth", "console:StrongPass123", "Root HTTP basic auth (user:pass)")
	dryRun := flag.Bool("dry-run", false, "Print JSON envelopes to stdout without publishing to MQTT")
	flag.Parse()

	fmt.Println("=================================================================")
	fmt.Println("🛡️  QUOTAGUARD: AUTONOMOUS LINUX & GPU COMPUTE SIMULATOR")
	fmt.Println("=================================================================")
	fmt.Printf("Node Target:    %s (Cluster: %s)\n", *nodeID, *clusterID)
	if *faultMode != "" {
		fmt.Printf("Fault Scenario: %s\n", strings.ToUpper(*faultMode))
	} else {
		fmt.Println("Scenario:       STEADY_STATE_HEALTHY (>95% SLA)")
		fmt.Println("ℹ️  Note: Steady-state healthy telemetry generates ComputeHealthProof (SLA compliance).")
		fmt.Println("   To trigger Autonomous Quarantine, run with: --fault ecc | thermal | pcie | nvme | steal")
	}
	fmt.Printf("Emission Count: %d (Interval: %v)\n", *count, *interval)
	fmt.Println("-----------------------------------------------------------------")

	var client mqtt.Client
	if !*dryRun {
		resolvedBroker := *brokerURL
		resolvedUser := ""
		resolvedPass := ""

		if resolvedBroker == "" {
			// Auto-discover MQTT WebSocket credentials from root gateway
			credURL := strings.TrimRight(*rootURL, "/") + "/api/v1/mqtt/credentials"
			req, err := http.NewRequest("GET", credURL, nil)
			if err == nil {
				parts := strings.SplitN(*authCreds, ":", 2)
				if len(parts) == 2 {
					req.SetBasicAuth(parts[0], parts[1])
				}
				httpClient := &http.Client{Timeout: 5 * time.Second}
				if resp, err := httpClient.Do(req); err == nil && resp.StatusCode == http.StatusOK {
					defer resp.Body.Close()
					var res struct {
						Success bool `json:"success"`
						Details struct {
							WSURL    string `json:"ws_url"`
							Username string `json:"username"`
							Password string `json:"password"`
						} `json:"details"`
					}
					bodyBytes, _ := io.ReadAll(resp.Body)
					if err := json.Unmarshal(bodyBytes, &res); err == nil && res.Success && res.Details.WSURL != "" {
						resolvedBroker = res.Details.WSURL
						resolvedUser = res.Details.Username
						resolvedPass = res.Details.Password
					}
				}
			}
		}

		if resolvedBroker == "" {
			resolvedBroker = "tcp://127.0.0.1:1883"
		}

		opts := mqtt.NewClientOptions().AddBroker(resolvedBroker)
		opts.SetClientID(fmt.Sprintf("quotaguard-sim-%d", rand.Intn(10000)))
		opts.SetCleanSession(true)
		opts.SetConnectTimeout(5 * time.Second)

		if strings.HasPrefix(resolvedBroker, "tls://") || strings.HasPrefix(resolvedBroker, "ssl://") || strings.HasPrefix(resolvedBroker, "wss://") {
			opts.SetTLSConfig(&tls.Config{InsecureSkipVerify: true})
		}

		if resolvedUser != "" {
			opts.SetUsername(resolvedUser)
			opts.SetPassword(resolvedPass)
		} else {
			u, err := url.Parse(resolvedBroker)
			if err == nil && u.User != nil {
				opts.SetUsername(u.User.Username())
				if p, ok := u.User.Password(); ok {
					opts.SetPassword(p)
				}
			}
		}

		client = mqtt.NewClient(opts)
		if token := client.Connect(); token.Wait() && token.Error() != nil {
			fmt.Printf("⚠️ MQTT Broker Connection Error: %v\n", token.Error())
			fmt.Println("👉 Falling back to DRY-RUN mode (printing generated envelopes to stdout)...")
			*dryRun = true
		} else {
			defer client.Disconnect(250)
			fmt.Printf("✅ Connected to MQTT Ingress Broker at %s\n", resolvedBroker)
		}
	}

	for i := 1; i <= *count; i++ {
		isFinalFaultSample := (i == *count) || (*count == 1)
		activeFault := ""
		if isFinalFaultSample && *faultMode != "" {
			activeFault = *faultMode
		}

		envelope := buildTelemetryEnvelope(*nodeID, *clusterID, activeFault)
		data, err := json.MarshalIndent(envelope, "", "  ")
		if err != nil {
			fmt.Fprintf(os.Stderr, "Serialization error: %v\n", err)
			return
		}

		if *dryRun {
			fmt.Printf("\n📦 [SAMPLE %d/%d] - Status: %s\n", i, *count, envelope.Fields.(ComputeNodeTelemetryFields).Status)
			fmt.Println(string(data))
		} else {
			token := client.Publish("bindu/in", 1, false, data)
			token.Wait()
			if token.Error() != nil {
				fmt.Printf("❌ Publish error: %v\n", token.Error())
			} else {
				fmt.Printf("[%s] Emitted ComputeNodeTelemetry for %s (Status: %s)\n",
					time.Now().Format("15:04:05"), *nodeID, envelope.Fields.(ComputeNodeTelemetryFields).Status)
			}
		}

		if i < *count {
			time.Sleep(*interval)
		}
	}

	fmt.Println("-----------------------------------------------------------------")
	fmt.Println("✅ Simulation execution completed.")
}

func buildTelemetryEnvelope(nodeID, clusterID, fault string) BinduMessageEnvelope {
	nowUTC := time.Now().UTC().Format(time.RFC3339)

	// Baseline healthy metrics
	cpuUtil := 38.5 + rand.Float64()*10.0
	cpuSteal := 0.2 + rand.Float64()*0.4
	memUsed := 142.0 + rand.Float64()*15.0
	memTotal := 512.0
	psiMem := 0.0
	nvmeReadLat := 0.6 + rand.Float64()*0.4
	nvmeWriteLat := 1.8 + rand.Float64()*1.2
	nvmeQD := 4
	nicSpeed := 400.0
	nicDrops := 0
	status := "HEALTHY"

	// Baseline NVIDIA H100 SXM5 80GB
	gpuTemp := 52.0 + rand.Float64()*6.0
	gpuMemTemp := 58.0 + rand.Float64()*5.0
	gpuPower := 380.0 + rand.Float64()*40.0
	pcieGen := 5
	pcieWidth := 16
	eccSingle := 8 + rand.Intn(5)
	eccDouble := 0
	thermalThrottle := false
	powerThrottle := false
	xidCode := 0

	// Inject fault if requested
	switch fault {
	case "thermal":
		gpuTemp = 93.4
		gpuMemTemp = 99.2
		thermalThrottle = true
		status = "DEGRADED"
		fmt.Println("🔥 [FAULT ACTIVATED] GPU Core Overheating (>93°C) & HW Thermal Throttling Active")
	case "ecc":
		eccDouble = 4
		xidCode = 48 // NVIDIA Xid 48: Double-bit uncorrectable ECC error
		status = "CRITICAL"
		fmt.Println("💥 [FAULT ACTIVATED] Uncorrectable Double-Bit ECC Memory Error Burst (Xid 48)")
	case "nvme":
		nvmeWriteLat = 88.5 // 88.5 ms stall
		nvmeQD = 256
		status = "WARNING"
		fmt.Println("⚠️ [FAULT ACTIVATED] Direct NVMe Storage I/O Latency Stall (>88ms queue stall)")
	case "pcie":
		pcieGen = 1
		pcieWidth = 1 // Downgraded from x16 to x1
		xidCode = 79  // NVIDIA Xid 79: GPU fallen off the bus
		status = "CRITICAL"
		fmt.Println("⚡ [FAULT ACTIVATED] PCIe Fabric Link Degradation (Gen5 x16 -> Gen1 x1, Xid 79)")
	case "steal":
		cpuSteal = 41.5
		status = "DEGRADED"
		fmt.Println("☁️ [FAULT ACTIVATED] Hypervisor vCPU Steal Saturation (41.5% CPU steal)")
	}

	gpuState := GPUHardwareState{
		GPUIndex:                0,
		Model:                   "NVIDIA H100 SXM5 80GB",
		UtilizationGPUPct:       96.5,
		UtilizationMemoryPct:    72.0,
		TemperatureGPUC:         gpuTemp,
		TemperatureMemoryC:      gpuMemTemp,
		PowerDrawWatts:          gpuPower,
		PowerLimitWatts:         700.0,
		PCIeLinkGen:             pcieGen,
		PCIeLinkWidth:           pcieWidth,
		ECCSingleBitErrors:      eccSingle,
		ECCDoubleBitErrors:      eccDouble,
		ThermalThrottlingActive: thermalThrottle,
		PowerThrottlingActive:   powerThrottle,
		XidLastError:            xidCode,
	}

	fields := ComputeNodeTelemetryFields{
		NodeID:                   nodeID,
		ClusterID:                clusterID,
		Timestamp:                nowUTC,
		CPUUtilizationPct:        cpuUtil,
		CPUStealPct:              cpuSteal,
		MemoryUsedGB:             memUsed,
		MemoryTotalGB:            memTotal,
		MemoryPressurePSISome10s: psiMem,
		NVMeReadLatencyMS:        nvmeReadLat,
		NVMeWriteLatencyMS:       nvmeWriteLat,
		NVMeQueueDepth:           nvmeQD,
		PCIeNICLinkSpeedGbps:     nicSpeed,
		PCIeNICRXDropCount:       nicDrops,
		GPUs:                     []GPUHardwareState{gpuState},
		KernelVersion:            "6.8.0-49-generic",
		DriverVersion:            "550.90.07",
		Status:                   status,
	}

	return BinduMessageEnvelope{
		Type:     "ComputeNodeTelemetry",
		ID:       fmt.Sprintf("msg-%s-%d", nodeID, time.Now().UnixNano()),
		When:     nowUTC,
		Group:    "compute-marketplace-broker",
		Producer: nodeID,
		User:     "quotaguard-probe",
		NodeDest: "root",
		Fields:   fields,
	}
}
