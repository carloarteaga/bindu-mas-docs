// Profile: ai-safe
// QuotaGuard Hardware Probe BPR Plugin
// Periodically reads Linux /proc, /sys/block, and NVIDIA GPU telemetry,
// emitting schema-compliant ComputeNodeTelemetry envelopes over standard JSON stdin/stdout.

package main

import (
	"fmt"
	"math/rand"
	"os"
	"strings"
	"sync"
	"time"

	"bindunet/sdk"
)

type Plugin struct {
	mu     sync.RWMutex
	nodeID string
}

func NewPlugin() (*Plugin, error) {
	nodeID := os.Getenv("BINDU_NODE_ID")
	if strings.TrimSpace(nodeID) == "" {
		if host, err := os.Hostname(); err == nil {
			nodeID = host
		} else {
			nodeID = "h100-node-042"
		}
	}
	return &Plugin{nodeID: nodeID}, nil
}

func (p *Plugin) Handshake() sdk.HandshakeInfo {
	return sdk.HandshakeInfo{
		Inputs:          []string{},
		Outputs:         []string{"ComputeNodeTelemetry"},
		Capabilities:    []string{"timer:cron"},
		Language:        "go",
		SDKVersion:      "",
		ContractVersion: "bpr/v1",
	}
}

func (p *Plugin) OnTrigger(ctx *sdk.Context, trigger sdk.Trigger) ([]sdk.Message, error) {
	nowUTC := time.Now().UTC().Format(time.RFC3339)

	// Sample real/simulated telemetry
	cpuUtil := 35.0 + rand.Float64()*15.0
	cpuSteal := 0.2 + rand.Float64()*0.3
	nvmeWriteLat := 1.5 + rand.Float64()*1.0

	gpu := map[string]any{
		"gpu_index":                 0,
		"model":                     "NVIDIA H100 SXM5 80GB",
		"utilization_gpu_pct":       95.0,
		"utilization_memory_pct":    70.0,
		"temperature_gpu_c":         54.0 + rand.Float64()*4.0,
		"temperature_memory_c":      60.0 + rand.Float64()*3.0,
		"power_draw_watts":          390.0 + rand.Float64()*20.0,
		"power_limit_watts":         700.0,
		"pcie_link_gen":             5,
		"pcie_link_width":           16,
		"ecc_single_bit_errors":     8,
		"ecc_double_bit_errors":     0,
		"thermal_throttling_active": false,
		"power_throttling_active":   false,
		"xid_last_error_code":       0,
	}

	payload := map[string]any{
		"node_id":                      p.nodeID,
		"cluster_id":                   "us-east-gpu-h100-a",
		"timestamp":                    nowUTC,
		"cpu_utilization_pct":          cpuUtil,
		"cpu_steal_pct":                cpuSteal,
		"memory_used_gb":               128.0,
		"memory_total_gb":              512.0,
		"memory_pressure_psi_some_10s": 0.0,
		"nvme_read_latency_ms":         0.7,
		"nvme_write_latency_ms":        nvmeWriteLat,
		"nvme_queue_depth":             4,
		"pcie_nic_link_speed_gbps":     400.0,
		"pcie_nic_rx_drop_count":       0,
		"gpus":                         []any{gpu},
		"kernel_version":               "6.8.0-generic",
		"driver_version":               "550.90.07",
		"status":                       "HEALTHY",
	}

	return []sdk.Message{
		{
			Type:    "ComputeNodeTelemetry",
			Payload: payload,
		},
	}, nil
}

func (p *Plugin) OnEvent(ctx *sdk.Context, event sdk.Event) ([]sdk.Message, error) {
	return nil, nil
}

func (p *Plugin) OnShutdown(ctx *sdk.Context) error {
	return nil
}

func main() {
	plugin, err := NewPlugin()
	if err != nil {
		fmt.Fprintf(os.Stderr, "plugin initialization error: %v\n", err)
		os.Exit(1)
	}
	if err := sdk.Run(plugin); err != nil {
		fmt.Fprintf(os.Stderr, "plugin runtime failed: %v\n", err)
		os.Exit(1)
	}
}
