// Bindu MCP Client Agent Simulator
// Connects to bindu-mcp-plugin (Streamable HTTP or Design-Time stdio) using the official
// github.com/modelcontextprotocol/go-sdk/mcp client, captures natural-language prompts,
// orchestrates tool calling via Ollama (/api/chat) or deterministic mock mode, and
// prints audited CEL guardrail verdicts ($correlation_id).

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
	"os/exec"
	"regexp"
	"strconv"
	"strings"
	"time"

	"bindunet/mcpserver"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

type simulatorConfig struct {
	transport    string
	endpoint     string
	token        string
	privKeyB64   string
	callerID     string
	insecureTLS  bool
	stdioBin     string
	baseDir      string
	llmMode      string
	ollamaURL    string
	ollamaModel  string
	prompt       string
	subscribeURI string
}

type bearerRoundTripper struct {
	token string
	base  http.RoundTripper
}

func (b *bearerRoundTripper) RoundTrip(r *http.Request) (*http.Response, error) {
	cloned := r.Clone(r.Context())
	if strings.TrimSpace(b.token) != "" {
		cloned.Header.Set("Authorization", "Bearer "+strings.TrimSpace(b.token))
	}
	return b.base.RoundTrip(cloned)
}

func main() {
	var cfg simulatorConfig
	flag.StringVar(&cfg.transport, "transport", "http", "MCP transport: http|stdio")
	flag.StringVar(&cfg.endpoint, "endpoint", "https://127.0.0.1:8443/mcp", "Streamable HTTP MCP endpoint")
	flag.StringVar(&cfg.token, "token", "", "Bearer EdDSA JWT token for Streamable HTTP")
	flag.StringVar(&cfg.privKeyB64, "private-key", "", "Optional base64url Ed25519 private key (64 bytes) to auto-mint a JWT")
	flag.StringVar(&cfg.callerID, "caller-id", "sim-agent", "Caller ID when minting JWT with --private-key")
	flag.BoolVar(&cfg.insecureTLS, "insecure-tls", false, "Skip TLS verification for local self-signed certs")
	flag.StringVar(&cfg.stdioBin, "stdio-bin", "bindu-mcp-plugin", "Binary path for --transport stdio")
	flag.StringVar(&cfg.baseDir, "base-dir", ".", "Bindu base-dir passed to --mcp-stdio")
	flag.StringVar(&cfg.llmMode, "llm", "mock", "Agent reasoning backend: mock|ollama")
	flag.StringVar(&cfg.ollamaURL, "ollama-url", "http://127.0.0.1:11434", "Ollama base URL")
	flag.StringVar(&cfg.ollamaModel, "ollama-model", "qwen2.5:7b", "Ollama model with tool-calling support")
	flag.StringVar(&cfg.prompt, "prompt", "", "Single prompt to execute non-interactively (empty = interactive REPL)")
	flag.StringVar(&cfg.subscribeURI, "subscribe", "", "Optional MCP resource URI to subscribe to (requires subscriptions.enabled=true on root)")
	flag.Parse()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
	defer cancel()

	if cfg.token == "" && strings.TrimSpace(cfg.privKeyB64) != "" {
		tok, err := mintToken(cfg.callerID, cfg.privKeyB64)
		if err != nil {
			fmt.Fprintf(os.Stderr, "Failed to mint EdDSA token: %v\n", err)
			os.Exit(1)
		}
		cfg.token = tok
	}

	updatesCh := make(chan string, 16)
	session, err := connectMCPSession(ctx, cfg, updatesCh)
	if err != nil {
		fmt.Fprintf(os.Stderr, "MCP connection failed: %v\n", err)
		os.Exit(1)
	}
	defer session.Close()

	tools, resources, templates, err := discoverCatalog(ctx, session)
	if err != nil {
		fmt.Fprintf(os.Stderr, "MCP discovery failed: %v\n", err)
		os.Exit(1)
	}

	initRes := session.InitializeResult()
	subSupported := initRes != nil && initRes.Capabilities != nil && initRes.Capabilities.Resources != nil && initRes.Capabilities.Resources.Subscribe
	fmt.Printf("Connected to Bindu MCP (%s). Tools=%d Resources=%d Templates=%d SubscribeSupported=%t\n",
		cfg.transport, len(tools), len(resources), len(templates), subSupported)
	for _, tl := range tools {
		fmt.Printf("  [Tool] %s — %s\n", tl.Name, tl.Description)
	}
	for _, r := range resources {
		fmt.Printf("  [Resource] %s\n", r.URI)
	}
	for _, rt := range templates {
		fmt.Printf("  [Template] %s\n", rt.URITemplate)
	}
	fmt.Println()

	if subURI := strings.TrimSpace(cfg.subscribeURI); subURI != "" {
		if !subSupported {
			fmt.Fprintf(os.Stderr, "Server reports Resources.Subscribe=false (enable mcp_server.subscriptions.enabled on root)\n")
			os.Exit(1)
		}
		if err := session.Subscribe(ctx, &mcp.SubscribeParams{URI: subURI}); err != nil {
			fmt.Fprintf(os.Stderr, "MCP resources/subscribe failed for %s: %v\n", subURI, err)
			os.Exit(1)
		}
		fmt.Printf("Subscribed to %s. Waiting for CEL-filtered notifications/resources/updated (Ctrl+C to stop)...\n", subURI)
		for {
			select {
			case <-ctx.Done():
				return
			case updatedURI := <-updatesCh:
				fmt.Printf("\n<- [notifications/resources/updated] %s\n", updatedURI)
				readRes, err := session.ReadResource(ctx, &mcp.ReadResourceParams{URI: updatedURI})
				if err != nil {
					fmt.Fprintf(os.Stderr, "Post-notification ReadResource error: %v\n", err)
					continue
				}
				if len(readRes.Contents) > 0 {
					fmt.Printf("<- [Fresh Resource Snapshot]\n%s\n", readRes.Contents[0].Text)
				}
				effectivePrompt := strings.TrimSpace(cfg.prompt)
				if effectivePrompt == "" {
					effectivePrompt = fmt.Sprintf("Analiza la anomalía reciente en %s y verifica la salud/linaje en Bindu.", updatedURI)
				}
				if err := handlePrompt(ctx, session, cfg, tools, resources, templates, effectivePrompt); err != nil {
					fmt.Fprintf(os.Stderr, "Post-notification prompt error: %v\n", err)
				}
			}
		}
	}

	if strings.TrimSpace(cfg.prompt) != "" {
		if err := handlePrompt(ctx, session, cfg, tools, resources, templates, cfg.prompt); err != nil {
			fmt.Fprintf(os.Stderr, "Prompt execution error: %v\n", err)
			os.Exit(1)
		}
		return
	}

	fmt.Println("Interactive MCP Agent Simulator ready. Enter a prompt (or 'exit'):")
	scanner := bufio.NewScanner(os.Stdin)
	for {
		fmt.Print("\nprompt> ")
		if !scanner.Scan() {
			break
		}
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}
		if line == "exit" || line == "quit" {
			break
		}
		if err := handlePrompt(ctx, session, cfg, tools, resources, templates, line); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
		}
	}
}

func mintToken(callerID, privB64 string) (string, error) {
	raw, err := base64.RawURLEncoding.DecodeString(strings.TrimSpace(privB64))
	if err != nil {
		raw, err = base64.StdEncoding.DecodeString(strings.TrimSpace(privB64))
		if err != nil {
			return "", err
		}
	}
	if len(raw) != ed25519.PrivateKeySize {
		return "", fmt.Errorf("expected 64-byte Ed25519 private key, got %d", len(raw))
	}
	return mcpserver.SignEdDSAToken(mcpserver.EdDSAClaims{
		Sub:    callerID,
		Scopes: []string{"mcp:resources:read", "mcp:tools:propose"},
		Exp:    time.Now().Add(30 * time.Minute).Unix(),
	}, ed25519.PrivateKey(raw))
}

func connectMCPSession(ctx context.Context, cfg simulatorConfig, updatesCh chan<- string) (*mcp.ClientSession, error) {
	client := mcp.NewClient(&mcp.Implementation{Name: "bindu-mcp-simulator", Version: "1.0.0"}, &mcp.ClientOptions{
		ProgressNotificationHandler: func(_ context.Context, req *mcp.ProgressNotificationClientRequest) {
			if req != nil && req.Params != nil {
				fmt.Printf("<- [notifications/progress] %.2f/%.2f %s\n", req.Params.Progress, req.Params.Total, req.Params.Message)
			}
		},
		ResourceUpdatedHandler: func(_ context.Context, req *mcp.ResourceUpdatedNotificationRequest) {
			if req != nil && req.Params != nil && updatesCh != nil {
				select {
				case updatesCh <- req.Params.URI:
				default:
				}
			}
		},
	})
	if strings.EqualFold(strings.TrimSpace(cfg.transport), "stdio") {
		cmd := exec.CommandContext(ctx, cfg.stdioBin, "--mcp-stdio", "--base-dir", cfg.baseDir)
		return client.Connect(ctx, &mcp.CommandTransport{Command: cmd}, nil)
	}
	httpClient := &http.Client{
		Timeout: 30 * time.Second,
		Transport: &bearerRoundTripper{
			token: cfg.token,
			base: &http.Transport{
				TLSClientConfig: &tls.Config{InsecureSkipVerify: cfg.insecureTLS},
			},
		},
	}
	return client.Connect(ctx, &mcp.StreamableClientTransport{
		Endpoint:             cfg.endpoint,
		HTTPClient:           httpClient,
		DisableStandaloneSSE: strings.TrimSpace(cfg.subscribeURI) == "",
	}, nil)
}

func discoverCatalog(ctx context.Context, cs *mcp.ClientSession) ([]*mcp.Tool, []*mcp.Resource, []*mcp.ResourceTemplate, error) {
	var allTools []*mcp.Tool
	for cursor := ""; ; {
		tlRes, err := cs.ListTools(ctx, &mcp.ListToolsParams{Cursor: cursor})
		if err != nil {
			return nil, nil, nil, err
		}
		allTools = append(allTools, tlRes.Tools...)
		if tlRes.NextCursor == "" {
			break
		}
		cursor = tlRes.NextCursor
	}
	var allResources []*mcp.Resource
	for cursor := ""; ; {
		resList, err := cs.ListResources(ctx, &mcp.ListResourcesParams{Cursor: cursor})
		if err != nil {
			return nil, nil, nil, err
		}
		allResources = append(allResources, resList.Resources...)
		if resList.NextCursor == "" {
			break
		}
		cursor = resList.NextCursor
	}
	var allTemplates []*mcp.ResourceTemplate
	for cursor := ""; ; {
		tmplList, err := cs.ListResourceTemplates(ctx, &mcp.ListResourceTemplatesParams{Cursor: cursor})
		if err != nil {
			return nil, nil, nil, err
		}
		allTemplates = append(allTemplates, tmplList.ResourceTemplates...)
		if tmplList.NextCursor == "" {
			break
		}
		cursor = tmplList.NextCursor
	}
	return allTools, allResources, allTemplates, nil
}

func handlePrompt(
	ctx context.Context,
	cs *mcp.ClientSession,
	cfg simulatorConfig,
	tools []*mcp.Tool,
	resources []*mcp.Resource,
	templates []*mcp.ResourceTemplate,
	prompt string,
) error {
	if strings.EqualFold(strings.TrimSpace(cfg.llmMode), "ollama") {
		return runOllamaAgentLoop(ctx, cs, cfg, tools, resources, templates, prompt)
	}
	return runMockAgentLoop(ctx, cs, tools, resources, prompt)
}

var kvPattern = regexp.MustCompile(`(?i)(\d+(?:\.\d+)?)\s*k?v\b`)
var nodePattern = regexp.MustCompile(`(?i)\b(substation-[a-z0-9_-]+|node-[a-z0-9_-]+|root)\b`)

func runMockAgentLoop(ctx context.Context, cs *mcp.ClientSession, tools []*mcp.Tool, resources []*mcp.Resource, prompt string) error {
	lower := strings.ToLower(prompt)
	nodeID := "substation-1"
	if m := nodePattern.FindStringSubmatch(prompt); len(m) > 1 {
		nodeID = m[1]
	}

	// Step 1: Read bounded context when telemetry/health/docs are referenced.
	hasTelemetryTool := hasToolNamed(tools, "query_recent_events")
	if hasTelemetryTool && (strings.Contains(lower, "salud") || strings.Contains(lower, "health") || strings.Contains(lower, "mesh")) {
		fmt.Printf("-> [MCP resources/read] bindu://mesh/health\n")
		res, err := cs.ReadResource(ctx, &mcp.ReadResourceParams{URI: "bindu://mesh/health"})
		if err != nil {
			return err
		}
		fmt.Printf("<- [Resource Result]\n%s\n", res.Contents[0].Text)
	} else if hasResourceURI(resources, "bindu://docs/BINDU.md") && (strings.Contains(lower, "doc") || strings.Contains(lower, "bindu.md")) {
		fmt.Printf("-> [MCP resources/read] bindu://docs/BINDU.md\n")
		res, err := cs.ReadResource(ctx, &mcp.ReadResourceParams{URI: "bindu://docs/BINDU.md"})
		if err != nil {
			return err
		}
		preview := res.Contents[0].Text
		if len(preview) > 400 {
			preview = preview[:400] + "\n... (truncated)"
		}
		fmt.Printf("<- [Resource Result]\n%s\n", preview)
	} else if hasTelemetryTool {
		uri := fmt.Sprintf("bindu://nodes/%s/telemetry/latest", nodeID)
		fmt.Printf("-> [MCP resources/read] %s\n", uri)
		res, err := cs.ReadResource(ctx, &mcp.ReadResourceParams{URI: uri})
		if err != nil {
			fmt.Printf("   (resource note: %v)\n", err)
		} else {
			fmt.Printf("<- [Resource Result]\n%s\n", res.Contents[0].Text)
		}
	}

	// Step 2: Propose action via MCP tool if prompt expresses a setpoint/voltage command.
	if hasToolNamed(tools, "propose_breaker_setpoint") && (strings.Contains(lower, "setpoint") || strings.Contains(lower, "breaker") || strings.Contains(lower, "ajusta") || strings.Contains(lower, "prop") || kvPattern.MatchString(prompt)) {
		targetKV := 18.5
		if m := kvPattern.FindStringSubmatch(prompt); len(m) > 1 {
			if parsed, err := strconv.ParseFloat(m[1], 64); err == nil {
				targetKV = parsed
			}
		}
		args := map[string]any{
			"target_node":     nodeID,
			"idempotency_key": fmt.Sprintf("sim-%d", time.Now().UnixNano()),
			"proposed_fields": map[string]any{"target_kv": targetKV},
		}
		argsJSON, _ := json.Marshal(args)
		fmt.Printf("-> [MCP tools/call] propose_breaker_setpoint args=%s\n", string(argsJSON))
		res, err := cs.CallTool(ctx, &mcp.CallToolParams{
			Name:      "propose_breaker_setpoint",
			Arguments: args,
		})
		if err != nil {
			return err
		}
		for _, c := range res.Content {
			if tc, ok := c.(*mcp.TextContent); ok {
				fmt.Printf("<- [CEL Guardrail Verdict (isError=%t)]\n%s\n", res.IsError, tc.Text)
			}
		}
		return nil
	}

	if hasToolNamed(tools, "validate_message_types") && strings.Contains(lower, "valid") {
		args := map[string]any{"path": "public/console/docs/mcp-server/poc_message_types.json"}
		fmt.Printf("-> [MCP tools/call] validate_message_types args=%v\n", args)
		res, err := cs.CallTool(ctx, &mcp.CallToolParams{Name: "validate_message_types", Arguments: args})
		if err != nil {
			return err
		}
		for _, c := range res.Content {
			if tc, ok := c.(*mcp.TextContent); ok {
				fmt.Printf("<- [Studio Result]\n%s\n", tc.Text)
			}
		}
	}
	return nil
}

type ollamaChatReq struct {
	Model    string           `json:"model"`
	Messages []ollamaMessage  `json:"messages"`
	Tools    []map[string]any `json:"tools,omitempty"`
	Stream   bool             `json:"stream"`
	Options  map[string]any   `json:"options,omitempty"`
}

type ollamaMessage struct {
	Role      string           `json:"role"`
	Content   string           `json:"content"`
	ToolCalls []ollamaToolCall `json:"tool_calls,omitempty"`
}

type ollamaToolCall struct {
	Function struct {
		Name      string         `json:"name"`
		Arguments map[string]any `json:"arguments"`
	} `json:"function"`
}

type ollamaChatResp struct {
	Message ollamaMessage `json:"message"`
}

func runOllamaAgentLoop(
	ctx context.Context,
	cs *mcp.ClientSession,
	cfg simulatorConfig,
	tools []*mcp.Tool,
	resources []*mcp.Resource,
	templates []*mcp.ResourceTemplate,
	prompt string,
) error {
	ollamaTools := make([]map[string]any, 0, len(tools)+1)
	ollamaTools = append(ollamaTools, map[string]any{
		"type": "function",
		"function": map[string]any{
			"name":        "mcp_read_resource",
			"description": "Read a Bindu MCP resource URI (e.g. bindu://mesh/health or bindu://nodes/{node_id}/telemetry/latest).",
			"parameters": map[string]any{
				"type":       "object",
				"properties": map[string]any{"uri": map[string]any{"type": "string"}},
				"required":   []string{"uri"},
			},
		},
	})
	for _, tl := range tools {
		ollamaTools = append(ollamaTools, map[string]any{
			"type": "function",
			"function": map[string]any{
				"name":        tl.Name,
				"description": tl.Description,
				"parameters":  tl.InputSchema,
			},
		})
	}

	var catalogDesc strings.Builder
	catalogDesc.WriteString("You are an industrial Bindu MCP operator assistant. Available resources:\n")
	for _, r := range resources {
		catalogDesc.WriteString("- " + r.URI + "\n")
	}
	for _, rt := range templates {
		catalogDesc.WriteString("- " + rt.URITemplate + "\n")
	}

	messages := []ollamaMessage{
		{Role: "system", Content: catalogDesc.String()},
		{Role: "user", Content: prompt},
	}

	httpClient := &http.Client{Timeout: 300 * time.Second}
	activeCS := cs
	renewSession := func() error {
		_ = activeCS.Close()
		reconnected, recErr := connectMCPSession(ctx, cfg, nil)
		if recErr != nil {
			return recErr
		}
		activeCS = reconnected
		return nil
	}

	for turn := 0; turn < 5; turn++ {
		bodyBytes, _ := json.Marshal(ollamaChatReq{
			Model:    cfg.ollamaModel,
			Messages: messages,
			Tools:    ollamaTools,
			Stream:   false,
			Options: map[string]any{
				"num_ctx":     2048,
				"num_predict": 256,
				"temperature": 0,
			},
		})
		resp, err := httpClient.Post(strings.TrimRight(cfg.ollamaURL, "/")+"/api/chat", "application/json", bytes.NewReader(bodyBytes))
		if err != nil {
			return fmt.Errorf("ollama /api/chat failed: %w", err)
		}
		raw, _ := io.ReadAll(resp.Body)
		_ = resp.Body.Close()
		if resp.StatusCode != http.StatusOK {
			return fmt.Errorf("ollama HTTP %d: %s", resp.StatusCode, string(raw))
		}
		var decoded ollamaChatResp
		if err := json.Unmarshal(raw, &decoded); err != nil {
			return err
		}
		messages = append(messages, decoded.Message)
		if len(decoded.Message.ToolCalls) == 0 {
			fmt.Printf("<- [Ollama Assistant]\n%s\n", decoded.Message.Content)
			return nil
		}

		for _, tc := range decoded.Message.ToolCalls {
			var toolOut string
			if tc.Function.Name == "mcp_read_resource" {
				uri, _ := tc.Function.Arguments["uri"].(string)
				fmt.Printf("-> [Ollama -> MCP resources/read] %s\n", uri)
				r, err := activeCS.ReadResource(ctx, &mcp.ReadResourceParams{URI: uri})
				if isSessionExpiredErr(err) {
					if recErr := renewSession(); recErr == nil {
						r, err = activeCS.ReadResource(ctx, &mcp.ReadResourceParams{URI: uri})
					}
				}
				if err != nil {
					toolOut = fmt.Sprintf(`{"error":%q}`, err.Error())
				} else if len(r.Contents) > 0 {
					toolOut = r.Contents[0].Text
				}
			} else {
				cleanArgs := stripNilValues(tc.Function.Arguments)
				fmt.Printf("-> [Ollama -> MCP tools/call] %s args=%v\n", tc.Function.Name, cleanArgs)
				res, err := activeCS.CallTool(ctx, &mcp.CallToolParams{
					Name:      tc.Function.Name,
					Arguments: cleanArgs,
				})
				if isSessionExpiredErr(err) {
					if recErr := renewSession(); recErr == nil {
						res, err = activeCS.CallTool(ctx, &mcp.CallToolParams{
							Name:      tc.Function.Name,
							Arguments: cleanArgs,
						})
					}
				}
				if err != nil {
					toolOut = fmt.Sprintf(`{"error":%q}`, err.Error())
				} else if len(res.Content) > 0 {
					if txt, ok := res.Content[0].(*mcp.TextContent); ok {
						toolOut = txt.Text
					}
				}
			}
			fmt.Printf("<- [MCP Result]\n%s\n", toolOut)
			messages = append(messages, ollamaMessage{Role: "tool", Content: toolOut})
		}
	}
	return nil
}

func stripNilValues(m map[string]any) map[string]any {
	if len(m) == 0 {
		return map[string]any{}
	}
	out := make(map[string]any, len(m))
	for k, v := range m {
		if v == nil {
			continue
		}
		if sub, ok := v.(map[string]any); ok {
			out[k] = stripNilValues(sub)
			continue
		}
		out[k] = v
	}
	return out
}

func isSessionExpiredErr(err error) bool {
	if err == nil {
		return false
	}
	lower := strings.ToLower(err.Error())
	return strings.Contains(lower, "session not found") || strings.Contains(lower, "404")
}

func hasToolNamed(tools []*mcp.Tool, name string) bool {
	for _, tl := range tools {
		if tl.Name == name {
			return true
		}
	}
	return false
}

func hasResourceURI(resources []*mcp.Resource, uri string) bool {
	for _, r := range resources {
		if r.URI == uri {
			return true
		}
	}
	return false
}
