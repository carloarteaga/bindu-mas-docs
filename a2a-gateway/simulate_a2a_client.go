// Bindu A2A Client Agent Simulator
// Discovers AgentCard from bindu-a2a-plugin (/.well-known/agent-card.json), connects over
// official github.com/a2aproject/a2a-go/v2/a2aclient (JSONRPC or HTTP+JSON REST + SSE),
// captures natural-language prompts via Ollama (/api/chat) or deterministic --llm mock mode,
// supports multi-turn TASK_STATE_INPUT_REQUIRED continuation and CancelTask, and optionally
// verifies $correlation_id lineage in Bindu's SQL ledger (/api/v1/messages/sql).

package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/tls"
	"encoding/base64"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"regexp"
	"strconv"
	"strings"
	"time"

	"bindunet/a2agateway"

	"github.com/a2aproject/a2a-go/v2/a2a"
	"github.com/a2aproject/a2a-go/v2/a2aclient"
)

type a2aSimulatorConfig struct {
	baseURL      string
	transport    string
	origin       string
	token        string
	privKeyB64   string
	callerID     string
	scopes       string
	insecureTLS  bool
	stream       bool
	llmMode      string
	ollamaURL    string
	ollamaModel  string
	prompt       string
	rootSQLURL   string
	rootAuth     string
	cancelTaskID string
}

type a2aAuthTransport struct {
	token  string
	origin string
	base   http.RoundTripper
}

func (t *a2aAuthTransport) RoundTrip(r *http.Request) (*http.Response, error) {
	cloned := r.Clone(r.Context())
	if strings.TrimSpace(t.token) != "" {
		cloned.Header.Set("Authorization", "Bearer "+strings.TrimSpace(t.token))
	}
	if strings.TrimSpace(t.origin) != "" && cloned.Header.Get("Origin") == "" {
		cloned.Header.Set("Origin", strings.TrimSpace(t.origin))
	}
	return t.base.RoundTrip(cloned)
}

func main() {
	var cfg a2aSimulatorConfig
	flag.StringVar(&cfg.baseURL, "base-url", "https://127.0.0.1:8447", "A2A gateway base URL serving /.well-known/agent-card.json")
	flag.StringVar(&cfg.transport, "transport", "jsonrpc", "A2A protocol binding: jsonrpc|rest")
	flag.StringVar(&cfg.origin, "origin", "https://127.0.0.1", "Origin header matching a2a_gateway.allowed_origins")
	flag.StringVar(&cfg.token, "token", "", "Bearer EdDSA JWT token")
	flag.StringVar(&cfg.privKeyB64, "private-key", "", "Optional base64url/base64 Ed25519 private key (64 bytes) to auto-mint JWT")
	flag.StringVar(&cfg.callerID, "caller-id", "agent-ops-01", "Caller ID when minting EdDSA JWT with --private-key")
	flag.StringVar(&cfg.scopes, "scopes", "a2a:card:read,a2a:tasks:send,a2a:tasks:read,a2a:tasks:cancel", "Comma-separated scopes when minting JWT")
	flag.BoolVar(&cfg.insecureTLS, "insecure-tls", false, "Skip TLS verification for self-signed local A2A gateway certs")
	flag.BoolVar(&cfg.stream, "stream", false, "Use SendStreamingMessage SSE instead of synchronous SendMessage")
	flag.StringVar(&cfg.llmMode, "llm", "mock", "Prompt reasoning backend: mock|ollama")
	flag.StringVar(&cfg.ollamaURL, "ollama-url", "http://127.0.0.1:11434", "Ollama base URL")
	flag.StringVar(&cfg.ollamaModel, "ollama-model", "qwen2.5:7b", "Ollama model with tool calling")
	flag.StringVar(&cfg.prompt, "prompt", "", "Single prompt to execute non-interactively (empty = interactive REPL)")
	flag.StringVar(&cfg.rootSQLURL, "root-url", "", "Optional bindu-root API URL (e.g. http://127.0.0.1:8080) to verify $correlation_id in v_messages")
	flag.StringVar(&cfg.rootAuth, "auth", "", "Optional Basic Auth (user:pass) for --root-url /api/v1/messages/sql")
	flag.StringVar(&cfg.cancelTaskID, "cancel-task", "", "Optional A2A task ID to cancel immediately and exit")
	flag.Parse()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
	defer cancel()

	if cfg.token == "" && strings.TrimSpace(cfg.privKeyB64) != "" {
		tok, err := mintA2AToken(cfg.callerID, cfg.scopes, cfg.privKeyB64)
		if err != nil {
			fmt.Fprintf(os.Stderr, "Failed to mint EdDSA JWT: %v\n", err)
			os.Exit(1)
		}
		cfg.token = tok
	}

	httpClient := buildHTTPClient(cfg)
	card, err := discoverAgentCard(ctx, httpClient, strings.TrimRight(cfg.baseURL, "/"))
	if err != nil {
		fmt.Fprintf(os.Stderr, "AgentCard discovery failed: %v\n", err)
		os.Exit(1)
	}
	printAgentCardSummary(card)

	client, err := connectA2AClient(ctx, cfg, httpClient, card)
	if err != nil {
		fmt.Fprintf(os.Stderr, "Failed to initialize A2A client: %v\n", err)
		os.Exit(1)
	}
	defer client.Destroy()

	if strings.TrimSpace(cfg.cancelTaskID) != "" {
		task, err := client.CancelTask(ctx, &a2a.CancelTaskRequest{ID: a2a.TaskID(strings.TrimSpace(cfg.cancelTaskID))})
		if err != nil {
			fmt.Fprintf(os.Stderr, "CancelTask(%s) failed: %v\n", cfg.cancelTaskID, err)
			os.Exit(1)
		}
		fmt.Printf("Canceled Task %s -> state=%s\n", task.ID, task.Status.State)
		return
	}

	if strings.TrimSpace(cfg.prompt) != "" {
		if err := runSinglePrompt(ctx, cfg, httpClient, client, card, cfg.prompt, nil); err != nil {
			fmt.Fprintf(os.Stderr, "Execution failed: %v\n", err)
			os.Exit(1)
		}
		return
	}

	fmt.Println("\nInteractive Bindu A2A Simulator REPL")
	fmt.Println("Commands: /skills | /cancel <task_id> | /get <task_id> | quit")
	fmt.Println("Sample prompts:")
	fmt.Println("  1) Set substation-1 breaker to 13.8 kV")
	fmt.Println("  2) Set substation-1 breaker to 18.5 kV")
	fmt.Println("  3) Set substation-1 breaker to 30.0 kV")
	fmt.Println("  4) Propose breaker 14.0 kV (missing target_node -> input_required)")
	fmt.Println("  5) Inspect substation-1 with priority high")

	scanner := bufio.NewScanner(os.Stdin)
	for {
		fmt.Print("\na2a-operator> ")
		if !scanner.Scan() {
			break
		}
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}
		switch {
		case line == "quit" || line == "exit":
			return
		case line == "/skills":
			printAgentCardSummary(card)
		case strings.HasPrefix(line, "/cancel "):
			id := strings.TrimSpace(strings.TrimPrefix(line, "/cancel "))
			task, err := client.CancelTask(ctx, &a2a.CancelTaskRequest{ID: a2a.TaskID(id)})
			if err != nil {
				fmt.Printf("CancelTask error: %v\n", err)
			} else {
				fmt.Printf("Task %s -> state=%s\n", task.ID, task.Status.State)
			}
		case strings.HasPrefix(line, "/get "):
			id := strings.TrimSpace(strings.TrimPrefix(line, "/get "))
			task, err := client.GetTask(ctx, &a2a.GetTaskRequest{ID: a2a.TaskID(id)})
			if err != nil {
				fmt.Printf("GetTask error: %v\n", err)
			} else {
				printTaskResult(task)
			}
		default:
			if err := runSinglePrompt(ctx, cfg, httpClient, client, card, line, scanner); err != nil {
				fmt.Printf("Error: %v\n", err)
			}
		}
	}
}

func mintA2AToken(callerID, scopesCSV, privKeyB64 string) (string, error) {
	rawKey, err := decodeBase64Flexible(strings.TrimSpace(privKeyB64))
	if err != nil {
		return "", err
	}
	var priv ed25519.PrivateKey
	switch len(rawKey) {
	case ed25519.PrivateKeySize:
		priv = ed25519.PrivateKey(rawKey)
	case ed25519.SeedSize:
		priv = ed25519.NewKeyFromSeed(rawKey)
	default:
		return "", fmt.Errorf("expected 32-byte seed or 64-byte private key, got %d bytes", len(rawKey))
	}
	var scopes []string
	for _, s := range strings.Split(scopesCSV, ",") {
		if trimmed := strings.TrimSpace(s); trimmed != "" {
			scopes = append(scopes, trimmed)
		}
	}
	return a2agateway.SignEdDSAToken(a2agateway.EdDSAClaims{
		Sub:    callerID,
		Scopes: scopes,
		Exp:    time.Now().Add(1 * time.Hour).Unix(),
	}, priv)
}

func decodeBase64Flexible(s string) ([]byte, error) {
	for _, enc := range []*base64.Encoding{base64.RawURLEncoding, base64.URLEncoding, base64.StdEncoding, base64.RawStdEncoding} {
		if b, err := enc.DecodeString(s); err == nil {
			return b, nil
		}
	}
	return nil, fmt.Errorf("invalid base64 key encoding")
}

func buildHTTPClient(cfg a2aSimulatorConfig) *http.Client {
	tr := http.DefaultTransport.(*http.Transport).Clone()
	if cfg.insecureTLS {
		tr.TLSClientConfig = &tls.Config{InsecureSkipVerify: true} //nolint:gosec // local tutorial self-signed dev cert
	}
	return &http.Client{
		Timeout: 120 * time.Second,
		Transport: &a2aAuthTransport{
			token:  cfg.token,
			origin: cfg.origin,
			base:   tr,
		},
	}
}

func discoverAgentCard(ctx context.Context, client *http.Client, baseURL string) (*a2a.AgentCard, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, baseURL+"/.well-known/agent-card.json", nil)
	if err != nil {
		return nil, err
	}
	resp, err := client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	body, _ := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("HTTP %d: %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}
	var card a2a.AgentCard
	if err := json.Unmarshal(body, &card); err != nil {
		return nil, fmt.Errorf("parse AgentCard JSON: %w", err)
	}
	return &card, nil
}

func printAgentCardSummary(card *a2a.AgentCard) {
	fmt.Printf("=== Discovered A2A AgentCard ===\n")
	fmt.Printf("Name: %s | Version: %s\n", card.Name, card.Version)
	fmt.Printf("Capabilities: streaming=%t extendedCard=%t pushNotifications=%t\n",
		card.Capabilities.Streaming, card.Capabilities.ExtendedAgentCard, card.Capabilities.PushNotifications)
	fmt.Println("Interfaces:")
	for _, iface := range card.SupportedInterfaces {
		fmt.Printf("  - [%s] %s (v%s)\n", iface.ProtocolBinding, iface.URL, iface.ProtocolVersion)
	}
	fmt.Println("Skills:")
	for _, sk := range card.Skills {
		fmt.Printf("  - %s (%s): %s\n", sk.ID, sk.Name, sk.Description)
	}
}

func connectA2AClient(ctx context.Context, cfg a2aSimulatorConfig, httpClient *http.Client, card *a2a.AgentCard) (*a2aclient.Client, error) {
	wantBinding := a2a.TransportProtocolJSONRPC
	opt := a2aclient.WithJSONRPCTransport(httpClient)
	if strings.EqualFold(strings.TrimSpace(cfg.transport), "rest") {
		wantBinding = a2a.TransportProtocolHTTPJSON
		opt = a2aclient.WithRESTTransport(httpClient)
	}

	var selected []*a2a.AgentInterface
	for _, iface := range card.SupportedInterfaces {
		if iface != nil && iface.ProtocolBinding == wantBinding {
			selected = append(selected, iface)
		}
	}
	if len(selected) == 0 {
		base := strings.TrimRight(cfg.baseURL, "/")
		if wantBinding == a2a.TransportProtocolHTTPJSON {
			selected = append(selected, a2a.NewAgentInterface(base+"/a2a/v1", a2a.TransportProtocolHTTPJSON))
		} else {
			selected = append(selected, a2a.NewAgentInterface(base+"/a2a", a2a.TransportProtocolJSONRPC))
		}
	}
	return a2aclient.NewFromEndpoints(ctx, selected, a2aclient.WithDefaultsDisabled(), opt)
}

type plannedSkillCall struct {
	SkillID        string
	TargetNode     string
	ProposedFields map[string]any
	InputText      string
	AssistantNotes string
}

func runSinglePrompt(
	ctx context.Context,
	cfg a2aSimulatorConfig,
	httpClient *http.Client,
	client *a2aclient.Client,
	card *a2a.AgentCard,
	prompt string,
	scanner *bufio.Scanner,
) error {
	var plan *plannedSkillCall
	var err error
	if strings.EqualFold(strings.TrimSpace(cfg.llmMode), "ollama") {
		plan, err = planWithOllama(ctx, cfg, card, prompt)
		if err != nil {
			return fmt.Errorf("ollama planning: %w", err)
		}
	} else {
		plan = planWithMock(prompt)
	}

	if plan == nil {
		return nil
	}

	fmt.Printf("\n[Dispatching A2A Skill] skill_id=%s target_node=%q proposed_fields=%s\n",
		plan.SkillID, plan.TargetNode, compactJSON(plan.ProposedFields))

	taskResult, err := sendAndAwait(ctx, cfg, client, plan, "", "")
	if err != nil {
		return err
	}

	// Interactive multi-turn loop when CEL returns input_required
	for taskResult != nil && taskResult.Status.State == a2a.TaskStateInputRequired {
		reason := extractStatusText(taskResult.Status.Message)
		fmt.Printf("\n[TASK_STATE_INPUT_REQUIRED] task_id=%s context_id=%s\nPrompt: %s\n",
			taskResult.ID, taskResult.ContextID, reason)
		if scanner == nil {
			break
		}
		fmt.Print("Provide missing target_node (e.g. substation-1) or 'skip': ")
		if !scanner.Scan() {
			break
		}
		followUp := strings.TrimSpace(scanner.Text())
		if followUp == "" || followUp == "skip" {
			break
		}
		plan.TargetNode = followUp
		taskResult, err = sendAndAwait(ctx, cfg, client, plan, taskResult.ID, taskResult.ContextID)
		if err != nil {
			return err
		}
	}

	if taskResult != nil && cfg.rootSQLURL != "" {
		verifyCorrelationLineage(ctx, httpClient, cfg.rootSQLURL, cfg.rootAuth, string(taskResult.ID))
	}

	if taskResult != nil && strings.EqualFold(strings.TrimSpace(cfg.llmMode), "ollama") {
		brief, bErr := summarizeWithOllama(ctx, cfg, prompt, taskResult)
		if bErr == nil && brief != "" {
			fmt.Printf("\n[Ollama Grounded Summary]\n%s\n", brief)
		}
	}
	return nil
}

func sendAndAwait(
	ctx context.Context,
	cfg a2aSimulatorConfig,
	client *a2aclient.Client,
	plan *plannedSkillCall,
	taskID a2a.TaskID,
	contextID string,
) (*a2a.Task, error) {
	dataPayload := map[string]any{
		"skill_id":        plan.SkillID,
		"idempotency_key": fmt.Sprintf("sim-%d", time.Now().UnixNano()),
		"proposed_fields": plan.ProposedFields,
	}
	if strings.TrimSpace(plan.TargetNode) != "" {
		dataPayload["target_node"] = strings.TrimSpace(plan.TargetNode)
	}

	parts := []*a2a.Part{a2a.NewDataPart(dataPayload)}
	if strings.TrimSpace(plan.InputText) != "" {
		parts = append(parts, a2a.NewTextPart(plan.InputText))
	}

	var msg *a2a.Message
	if taskID != "" || contextID != "" {
		msg = a2a.NewMessageForTask(a2a.MessageRoleUser, &a2a.Task{ID: taskID, ContextID: contextID}, parts...)
	} else {
		msg = a2a.NewMessage(a2a.MessageRoleUser, parts...)
	}

	if !cfg.stream {
		res, err := client.SendMessage(ctx, &a2a.SendMessageRequest{Message: msg})
		if err != nil {
			return nil, err
		}
		if task, ok := res.(*a2a.Task); ok {
			printTaskResult(task)
			return task, nil
		}
		fmt.Printf("Response event: %#v\n", res)
		return nil, nil
	}

	var finalTask *a2a.Task
	var lastTaskID a2a.TaskID
	var lastContextID string
	for ev, err := range client.SendStreamingMessage(ctx, &a2a.SendMessageRequest{Message: msg}) {
		if err != nil {
			return finalTask, err
		}
		switch typed := ev.(type) {
		case *a2a.Task:
			finalTask = typed
			lastTaskID = typed.ID
			lastContextID = typed.ContextID
			fmt.Printf("  [SSE Task] id=%s state=%s\n", typed.ID, typed.Status.State)
		case *a2a.TaskStatusUpdateEvent:
			lastTaskID = typed.TaskID
			lastContextID = typed.ContextID
			fmt.Printf("  [SSE Status] id=%s state=%s terminal=%t msg=%s\n",
				typed.TaskID, typed.Status.State, typed.Status.State.Terminal(), extractStatusText(typed.Status.Message))
		case *a2a.TaskArtifactUpdateEvent:
			lastTaskID = typed.TaskID
			lastContextID = typed.ContextID
			fmt.Printf("  [SSE Artifact] id=%s artifact=%s name=%s parts=%d\n",
				typed.TaskID, typed.Artifact.ID, typed.Artifact.Name, len(typed.Artifact.Parts))
			for _, p := range typed.Artifact.Parts {
				if d, ok := p.Data().(map[string]any); ok {
					fmt.Printf("    Artifact Data: %s\n", compactJSON(d))
				}
			}
		}
	}

	if lastTaskID != "" {
		if got, err := client.GetTask(ctx, &a2a.GetTaskRequest{ID: lastTaskID}); err == nil {
			finalTask = got
			printTaskResult(got)
		} else if finalTask == nil {
			finalTask = &a2a.Task{ID: lastTaskID, ContextID: lastContextID}
		}
	}
	return finalTask, nil
}

var (
	kvNumberPattern   = regexp.MustCompile(`(?i)(\d+(?:\.\d+)?)\s*kv\b`)
	bareNumberPattern = regexp.MustCompile(`\b(\d+(?:\.\d+)?)\b`)
)

func planWithMock(prompt string) *plannedSkillCall {
	lower := strings.ToLower(prompt)
	targetNode := "substation-1"
	if strings.Contains(lower, "root") {
		targetNode = "root"
	}
	if strings.Contains(lower, "missing") || strings.Contains(lower, "sin nodo") || strings.Contains(lower, "ask") {
		targetNode = ""
	}

	if strings.Contains(lower, "inspect") || strings.Contains(lower, "inspeccion") {
		priority := "normal"
		if strings.Contains(lower, "high") || strings.Contains(lower, "alta") || strings.Contains(lower, "urgent") {
			priority = "high"
		}
		return &plannedSkillCall{
			SkillID:    "dispatch_substation_inspection",
			TargetNode: targetNode,
			ProposedFields: map[string]any{
				"substation_id": targetNode,
				"priority":      priority,
			},
			InputText: prompt,
		}
	}

	targetKV := 13.8
	if matches := kvNumberPattern.FindStringSubmatch(prompt); len(matches) >= 2 {
		if parsed, err := strconv.ParseFloat(matches[1], 64); err == nil {
			targetKV = parsed
		}
	} else if matches := bareNumberPattern.FindStringSubmatch(prompt); len(matches) >= 2 {
		if parsed, err := strconv.ParseFloat(matches[1], 64); err == nil {
			targetKV = parsed
		}
	}
	return &plannedSkillCall{
		SkillID:    "propose_breaker_setpoint",
		TargetNode: targetNode,
		ProposedFields: map[string]any{
			"target_kv": targetKV,
		},
		InputText: prompt,
	}
}

func planWithOllama(ctx context.Context, cfg a2aSimulatorConfig, card *a2a.AgentCard, prompt string) (*plannedSkillCall, error) {
	tools := make([]map[string]any, 0, len(card.Skills))
	for _, sk := range card.Skills {
		props := map[string]any{
			"target_node": map[string]any{"type": "string", "description": "Target mesh node ID (e.g. substation-1 or root)"},
		}
		if sk.ID == "propose_breaker_setpoint" {
			props["target_kv"] = map[string]any{"type": "number", "description": "Proposed breaker voltage setpoint in kV"}
		} else {
			props["substation_id"] = map[string]any{"type": "string", "description": "Substation identifier"}
			props["priority"] = map[string]any{"type": "string", "enum": []string{"normal", "high"}}
		}
		tools = append(tools, map[string]any{
			"type": "function",
			"function": map[string]any{
				"name":        sk.ID,
				"description": sk.Description,
				"parameters": map[string]any{
					"type":       "object",
					"properties": props,
				},
			},
		})
	}

	reqBody := map[string]any{
		"model":  cfg.ollamaModel,
		"stream": false,
		"messages": []map[string]any{
			{"role": "system", "content": "You are an external orchestrator calling Bindu A2A skills. Call one tool matching the operator request; never invent verification verdicts."},
			{"role": "user", "content": prompt},
		},
		"tools": tools,
	}

	respMap, err := callOllamaChat(ctx, cfg.ollamaURL, reqBody)
	if err != nil {
		return nil, err
	}
	msgMap, _ := respMap["message"].(map[string]any)
	toolCalls, _ := msgMap["tool_calls"].([]any)
	if len(toolCalls) == 0 {
		// Fallback to deterministic parser when smaller local models emit plain text.
		fmt.Println("[Ollama returned plain text without tool_calls; falling back to deterministic skill parser]")
		return planWithMock(prompt), nil
	}

	firstCall, _ := toolCalls[0].(map[string]any)
	fn, _ := firstCall["function"].(map[string]any)
	skillID, _ := fn["name"].(string)
	args, _ := fn["arguments"].(map[string]any)
	targetNode, _ := args["target_node"].(string)
	if targetNode == "" {
		targetNode = "substation-1"
	}
	proposed := map[string]any{}
	for k, v := range args {
		if k != "target_node" {
			proposed[k] = v
		}
	}
	return &plannedSkillCall{
		SkillID:        strings.TrimSpace(skillID),
		TargetNode:     targetNode,
		ProposedFields: proposed,
		InputText:      prompt,
	}, nil
}

func summarizeWithOllama(ctx context.Context, cfg a2aSimulatorConfig, prompt string, task *a2a.Task) (string, error) {
	taskJSON, _ := json.Marshal(task)
	reqBody := map[string]any{
		"model":  cfg.ollamaModel,
		"stream": false,
		"messages": []map[string]any{
			{"role": "system", "content": "Summarize the verified Bindu A2A Task outcome concisely without modifying numbers."},
			{"role": "user", "content": fmt.Sprintf("Operator prompt: %s\nVerified A2A Task JSON:\n%s", prompt, string(taskJSON))},
		},
	}
	respMap, err := callOllamaChat(ctx, cfg.ollamaURL, reqBody)
	if err != nil {
		return "", err
	}
	msgMap, _ := respMap["message"].(map[string]any)
	content, _ := msgMap["content"].(string)
	return strings.TrimSpace(content), nil
}

func callOllamaChat(ctx context.Context, ollamaURL string, payload map[string]any) (map[string]any, error) {
	raw, err := json.Marshal(payload)
	if err != nil {
		return nil, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(ollamaURL, "/")+"/api/chat", bytes.NewReader(raw))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := (&http.Client{Timeout: 90 * time.Second}).Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	body, _ := io.ReadAll(io.LimitReader(resp.Body, 2<<20))
	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("Ollama HTTP %d: %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}
	var parsed map[string]any
	if err := json.Unmarshal(body, &parsed); err != nil {
		return nil, err
	}
	return parsed, nil
}

func verifyCorrelationLineage(ctx context.Context, _ *http.Client, rootURL, basicAuth, corrID string) {
	sqlStmt := fmt.Sprintf(
		`SELECT "$id", "$type", "$producer", "$when", fields FROM v_messages WHERE json_extract(raw_json, '$.$correlation_id') = '%s' OR "$id" = '%s' ORDER BY "$arriveTime" ASC LIMIT 20`,
		strings.ReplaceAll(corrID, "'", "''"),
		strings.ReplaceAll(corrID, "'", "''"),
	)
	reqBody, _ := json.Marshal(map[string]any{"sql": sqlStmt})
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(rootURL, "/")+"/api/v1/messages/sql", bytes.NewReader(reqBody))
	if err != nil {
		return
	}
	req.Header.Set("Content-Type", "application/json")
	if parts := strings.SplitN(basicAuth, ":", 2); len(parts) == 2 {
		req.SetBasicAuth(parts[0], parts[1])
	}
	sqlClient := &http.Client{Timeout: 30 * time.Second}
	resp, err := sqlClient.Do(req)
	if err != nil {
		fmt.Printf("[Lineage Check] skipped (%v)\n", err)
		return
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	fmt.Printf("[v_messages $correlation_id=%s HTTP %d]\n%s\n", corrID, resp.StatusCode, strings.TrimSpace(string(body)))
}

func printTaskResult(task *a2a.Task) {
	if task == nil {
		return
	}
	fmt.Printf("\n=== A2A Task Result ===\n")
	fmt.Printf("TaskID: %s | ContextID: %s | State: %s\n", task.ID, task.ContextID, task.Status.State)
	if reason := extractStatusText(task.Status.Message); reason != "" {
		fmt.Printf("Status Message: %s\n", reason)
	}
	for i, art := range task.Artifacts {
		fmt.Printf("Artifact[%d] id=%s name=%s:\n", i, art.ID, art.Name)
		for _, p := range art.Parts {
			if d, ok := p.Data().(map[string]any); ok {
				fmt.Printf("  %s\n", compactJSON(d))
			} else if t := p.Text(); t != "" {
				fmt.Printf("  %s\n", t)
			}
		}
	}
}

func extractStatusText(msg *a2a.Message) string {
	if msg == nil {
		return ""
	}
	var out []string
	for _, p := range msg.Parts {
		if t := strings.TrimSpace(p.Text()); t != "" {
			out = append(out, t)
		}
	}
	return strings.Join(out, " | ")
}

func compactJSON(v any) string {
	b, err := json.Marshal(v)
	if err != nil {
		return "{}"
	}
	return string(b)
}
