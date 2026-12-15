//go:build ignore

// ==============================================================================
// 🥔 Mobile Intake Scanner Simulator for Potato Processing Pipeline
// ==============================================================================
// Uploads optical slice images out-of-band to MinIO S3 storage (following the
// Bindu Media Storage Standard) and publishes PotatoBatchIngress to MQTT bindu/in.
// ==============================================================================

package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	mqtt "github.com/eclipse/paho.mqtt.golang"
	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
)

type PotatoBatchIngressFields struct {
	LotID                string  `json:"lot_id"`
	Variety              string  `json:"variety"`
	IntakeWeightKg       float64 `json:"intake_weight_kg"`
	AvgTransitTempC      float64 `json:"avg_transit_temp_c"`
	TransitDurationHours float64 `json:"transit_duration_hours"`
	OpticalSliceImageURI string  `json:"optical_slice_image_uri,omitempty"`
	OriginFarm           string  `json:"origin_farm,omitempty"`
	Timestamp            string  `json:"timestamp"`
}

type PotatoBatchIngressMessage struct {
	Type     string                   `json:"$type"`
	ID       string                   `json:"$id"`
	When     string                   `json:"$when"`
	Group    string                   `json:"$group"`
	Producer string                   `json:"$producer"`
	User     string                   `json:"$user"`
	NodeDest string                   `json:"$node-dest"`
	Fields   PotatoBatchIngressFields `json:"fields"`
}

func main() {
	// MQTT Flags
	host := flag.String("host", "192.168.12.160", "MQTT Broker Host")
	port := flag.Int("port", 1885, "MQTT Broker Port")
	user := flag.String("user", "console", "MQTT Username")
	pass := flag.String("pass", "StrongPass123", "MQTT Password")
	broker := flag.String("broker", "", "Explicit MQTT broker endpoint (e.g. ssl://192.168.12.160:1885)")

	// MinIO / Out-of-band Media Storage Flags
	s3Endpoint := flag.String("s3-endpoint", "http://192.168.12.160:9000", "MinIO / S3 Endpoint URL")
	accessKey := flag.String("access-key", "bindu-core-agent", "MinIO Access Key")
	secretKey := flag.String("secret-key", "bindu-media-123", "MinIO Secret Key")
	provider := flag.String("provider", "minio_local", "Storage Provider ID")
	bucket := flag.String("bucket", "raw", "Storage Bucket Name")
	srcDirFlag := flag.String("src-dir", "public/console/docs/potato-processing-pipeline-tutorial/pictures", "Directory containing source potato PNG images")

	// Potato Inspection Preset Flags
	potatoOption := flag.Int("potato", 1, "Select preset potato profile: 0 = no image (trigger_condition guard), 1 = papas-1.png (Cold Damaged CIS), 2 = Papas-2.png (Fresh Harvest), 3 = papas-3.png (Non-potato / Post-AI emit guard)")
	lotID := flag.String("lot-id", "", "Potato Batch / Lot ID (optional, auto-generated if empty)")
	variety := flag.String("variety", "", "Potato cultivar variety")
	temp := flag.Float64("temp", 0.0, "Average transit temperature (°C)")
	hours := flag.Float64("hours", 0.0, "Transit duration (hours)")
	weight := flag.Float64("weight", 0.0, "Intake batch weight (kg)")
	imgPath := flag.String("image", "", "Path to raw sliced potato image")
	nodeDest := flag.String("node-dest", "root", "Target node destination")
	rootURL := flag.String("root-url", "http://127.0.0.1:8080", "Bindu Root REST API URL for /api/v1/media/upload-url and /api/v1/media/resolve (set empty for direct MinIO fallback)")
	verifyUpload := flag.Bool("verify-upload", true, "Verify MinIO object readability via Bindu Storage REST (/api/v1/media/resolve) before publishing MQTT event")
	flag.Parse()

	// Handle preset potato selection (0, 1, 2, 3)
	var finalLotID, finalVariety, finalImgTarget string
	var finalTemp, finalHours, finalWeight float64

	switch *potatoOption {
	case 0:
		finalLotID = "lot-potato-noimage-000"
		finalVariety = "Russet Burbank (Missing Optical Slice)"
		finalTemp = 4.8
		finalHours = 20.0
		finalWeight = 24000.0
		finalImgTarget = ""
	case 1:
		finalLotID = "lot-potato-cold-001"
		finalVariety = "Russet Burbank (Cold-Stressed)"
		finalTemp = 4.8 // < 8.0°C causes Cold-Induced Sweetening (CIS)
		finalHours = 22.0
		finalWeight = 24500.0
		finalImgTarget = "papas-1.png"
	case 2:
		finalLotID = "lot-potato-fresh-002"
		finalVariety = "Atlantic (Optimal Harvest)"
		finalTemp = 11.5 // >= 8.0°C starch remains stable
		finalHours = 14.0
		finalWeight = 28000.0
		finalImgTarget = "Papas-2.png"
	case 3:
		finalLotID = "lot-potato-invalid-003"
		finalVariety = "Unknown Produce (Optical Gate Rejection)"
		finalTemp = 11.5
		finalHours = 12.0
		finalWeight = 22000.0
		finalImgTarget = "papas-3.png"
	default:
		// Custom mode
		finalLotID = *lotID
		if finalLotID == "" {
			finalLotID = fmt.Sprintf("lot-potato-%d", time.Now().Unix()%10000)
		}
		finalVariety = *variety
		if finalVariety == "" {
			finalVariety = "Russet Burbank"
		}
		finalTemp = *temp
		if finalTemp == 0.0 {
			finalTemp = 4.8
		}
		finalHours = *hours
		if finalHours == 0.0 {
			finalHours = 18.0
		}
		finalWeight = *weight
		if finalWeight == 0.0 {
			finalWeight = 25000.0
		}
		finalImgTarget = "papas-1.png"
	}

	// Override if user explicitly specified flags
	if *lotID != "" {
		finalLotID = *lotID
	}
	if *variety != "" {
		finalVariety = *variety
	}
	if *temp != 0.0 {
		finalTemp = *temp
	}
	if *hours != 0.0 {
		finalHours = *hours
	}
	if *weight != 0.0 {
		finalWeight = *weight
	}
	if *imgPath != "" {
		finalImgTarget = *imgPath
	}

	fmt.Println("=== Bindu Potato Intake Media Storage & Event Publisher ===")
	if strings.TrimSpace(*rootURL) != "" {
		fmt.Printf("Bindu Storage:  %s | Provider: %s | Bucket: %s\n", strings.TrimRight(*rootURL, "/"), *provider, *bucket)
	} else {
		fmt.Printf("MinIO Direct:   %s | Provider: %s | Bucket: %s\n", *s3Endpoint, *provider, *bucket)
	}
	fmt.Printf("MQTT Broker:    %s:%d | User: %s\n", *host, *port, *user)
	fmt.Println("--------------------------------------------------------")

	ctx := context.Background()

	// 1. Resolve and read slice image file from disk (skipped for profile 0 / empty image)
	var mediaURI string
	var resolvedPath string
	if strings.TrimSpace(finalImgTarget) == "" {
		resolvedPath = "<none>"
		fmt.Println("Profile 0 / no image configured: omitting optical_slice_image_uri and skipping MinIO upload.")
		fmt.Println()
	} else {
		var imgBytes []byte
		candidates := []string{
			finalImgTarget,
			filepath.Join(*srcDirFlag, finalImgTarget),
			filepath.Join(*srcDirFlag, filepath.Base(finalImgTarget)),
			filepath.Join("public/console/docs/potato-processing-pipeline-tutorial/pictures", filepath.Base(finalImgTarget)),
			filepath.Join("pictures", filepath.Base(finalImgTarget)),
		}

		for _, cand := range candidates {
			if cand == "" {
				continue
			}
			if data, readErr := os.ReadFile(cand); readErr == nil && len(data) > 0 {
				imgBytes = data
				resolvedPath = cand
				break
			}
		}

		if len(imgBytes) == 0 {
			fmt.Fprintf(os.Stderr, "Error: Could not read image file %q from candidates %v\n", finalImgTarget, candidates)
			os.Exit(1)
		}

		imgFileName := filepath.Base(resolvedPath)
		if imgFileName == "" || imgFileName == "." {
			imgFileName = "papas-1.png"
		}

		// Standard Semantic S3 Key: PotatoBatchIngress/{producer}/{filename}
		semanticObjectKey := fmt.Sprintf("PotatoBatchIngress/%s/%s", finalLotID, imgFileName)
		mediaURI = fmt.Sprintf("%s://%s/%s", *provider, *bucket, semanticObjectKey)

		contentType := "image/png"
		if strings.HasSuffix(strings.ToLower(imgFileName), ".jpg") || strings.HasSuffix(strings.ToLower(imgFileName), ".jpeg") {
			contentType = "image/jpeg"
		}

		// 2. Upload & Verify Out-of-Band Media Storage before publishing MQTT event
		cleanRootURL := strings.TrimRight(strings.TrimSpace(*rootURL), "/")
		if cleanRootURL != "" {
			httpClient := newInsecureHTTPClient(15 * time.Second)

			fmt.Printf("Requesting presigned upload URL from Bindu Storage (/api/v1/media/upload-url) for %s...\n", mediaURI)
			putURL, err := requestBinduMediaURL(ctx, httpClient, cleanRootURL, "/api/v1/media/upload-url", *user, *pass, *provider, *bucket, semanticObjectKey, "5m")
			if err != nil {
				fmt.Fprintf(os.Stderr, "Error requesting presigned PUT URL from Bindu Storage: %v\n", err)
				os.Exit(1)
			}

			fmt.Printf("Uploading %s (from local file %s, %d bytes) via presigned HTTP PUT...\n", imgFileName, resolvedPath, len(imgBytes))
			if err := uploadViaPresignedPUT(ctx, httpClient, putURL, contentType, imgBytes); err != nil {
				// If MinIO bucket didn't exist yet and direct S3 endpoint was given, create bucket and retry once.
				if strings.Contains(err.Error(), "NoSuchBucket") && strings.TrimSpace(*s3Endpoint) != "" {
					if ensureErr := ensureMinIOBucket(ctx, *s3Endpoint, *accessKey, *secretKey, *bucket); ensureErr == nil {
						err = uploadViaPresignedPUT(ctx, httpClient, putURL, contentType, imgBytes)
					}
				}
				if err != nil {
					fmt.Fprintf(os.Stderr, "Error uploading %s via Bindu Storage presigned URL: %v\n", semanticObjectKey, err)
					os.Exit(1)
				}
			}
			fmt.Printf("  Successfully uploaded %s to %s (%d bytes).\n", semanticObjectKey, mediaURI, len(imgBytes))

			if *verifyUpload {
				fmt.Printf("Validating MinIO object via Bindu Storage REST (/api/v1/media/resolve)...\n")
				if err := verifyViaBinduStorageResolve(ctx, httpClient, cleanRootURL, *user, *pass, *provider, *bucket, semanticObjectKey, imgBytes); err != nil {
					fmt.Fprintf(os.Stderr, "Error validating uploaded object %s via Bindu Storage REST: %v\n", mediaURI, err)
					os.Exit(1)
				}
				fmt.Printf("  ✅ Bindu Storage REST validation confirmed %s is readable in MinIO (%d bytes verified).\n", mediaURI, len(imgBytes))
			}
		} else {
			minioClient, err := initDirectMinIOClient(*s3Endpoint, *accessKey, *secretKey)
			if err != nil {
				fmt.Fprintf(os.Stderr, "Error initializing MinIO client: %v\n", err)
				os.Exit(1)
			}
			if err := ensureMinIOBucketWithClient(ctx, minioClient, *bucket); err != nil {
				fmt.Fprintf(os.Stderr, "Error ensuring bucket %q in MinIO: %v\n", *bucket, err)
				os.Exit(1)
			}
			fmt.Printf("Uploading %s (from local file %s) directly to MinIO bucket %q with key %q...\n", imgFileName, resolvedPath, *bucket, semanticObjectKey)
			_, putErr := minioClient.PutObject(ctx, *bucket, semanticObjectKey, bytes.NewReader(imgBytes), int64(len(imgBytes)), minio.PutObjectOptions{
				ContentType: contentType,
			})
			if putErr != nil {
				fmt.Fprintf(os.Stderr, "Error uploading %s to MinIO: %v\n", semanticObjectKey, putErr)
				os.Exit(1)
			}
			fmt.Printf("  Successfully uploaded %s to MinIO bucket %s (%d bytes)!\n", semanticObjectKey, *bucket, len(imgBytes))

			if *verifyUpload {
				if err := verifyMinIOObjectReadable(ctx, minioClient, *bucket, semanticObjectKey, imgBytes); err != nil {
					fmt.Fprintf(os.Stderr, "Error verifying uploaded object %s/%s in MinIO before MQTT publish: %v\n", *bucket, semanticObjectKey, err)
					os.Exit(1)
				}
				fmt.Printf("  ✅ Verified direct S3 read-after-write integrity for %s (%d bytes readable).\n", mediaURI, len(imgBytes))
			}
		}
		fmt.Println()
	}

	// 5. Build Envelope conforming strictly to Bindu Ingress Contract & Media-Storage Schema
	now := time.Now().UTC().Format(time.RFC3339)
	msg := PotatoBatchIngressMessage{
		Type:     "PotatoBatchIngress",
		ID:       fmt.Sprintf("scan-%s-%d", finalLotID, time.Now().UnixNano()%1000000),
		When:     now,
		Group:    "mesh",
		Producer: finalLotID, // Partition triplet ($type, $group, $producer) matches unique digital twin lot ID
		User:     *user,
		NodeDest: *nodeDest,
		Fields: PotatoBatchIngressFields{
			LotID:                finalLotID,
			Variety:              finalVariety,
			IntakeWeightKg:       finalWeight,
			AvgTransitTempC:      finalTemp,
			TransitDurationHours: finalHours,
			OpticalSliceImageURI: mediaURI,
			OriginFarm:           "Valley Farms Sector 4",
			Timestamp:            now,
		},
	}

	payload, err := json.MarshalIndent(msg, "", "  ")
	if err != nil {
		fmt.Fprintf(os.Stderr, "Failed to marshal JSON: %v\n", err)
		os.Exit(1)
	}

	fmt.Println("=================================================================")
	fmt.Printf("🥔 [MOBILE INTAKE SCANNER] Publishing PotatoBatchIngress for %s\n", finalLotID)
	fmt.Printf("   ├─ Selected Profile: Option %d (%s)\n", *potatoOption, resolvedPath)
	fmt.Printf("   ├─ Cultivar Variety: %s\n", finalVariety)
	fmt.Printf("   ├─ Intake Weight:    %.1f kg\n", finalWeight)
	fmt.Printf("   ├─ Avg Transit Temp: %.1f °C\n", finalTemp)
	if mediaURI == "" {
		fmt.Printf("   ├─ Out-of-Band URI:  <OMITTED> (Pre-AI CEL trigger_condition guard test)\n")
	} else {
		fmt.Printf("   ├─ Out-of-Band URI:  %s\n", mediaURI)
	}

	if *potatoOption == 0 {
		fmt.Println("   ├─ ⛔ MISSING OPTICAL SLICE IMAGE:")
		fmt.Println("   │  • Pre-AI CEL Gate: trigger_condition requires non-empty optical_slice_image_uri.")
		fmt.Println("   │  • Expected Result: semantic-ai-reactor blocks dispatch before calling llava-phi3.")
	} else if *potatoOption == 3 {
		fmt.Println("   ├─ 🚫 INVALID OPTICAL SUBJECT (papas-3.png):")
		fmt.Println("   │  • Post-AI CEL Gate: output_condition detects non-potato subject / optical rejection.")
		fmt.Println("   │  • Expected Result: Emits ErrorEvent before Modbus PLC dispatch.")
	} else if finalTemp < 8.0 {
		fmt.Printf("   ├─ 🚨 COLD STRESS DETECTED (%.1f °C < 8.0 °C):\n", finalTemp)
		fmt.Println("   │  • Model A Trigger: Cold-Induced Sweetening (CIS) detected.")
		fmt.Println("   │  • Optical AI (llava-phi3 / CEL): High sugar proxy C_RS >= 0.30 (> 0.20 threshold).")
		fmt.Println("   │  • Kinetic Scheduling: SystemScheduledEvent timer registered (30s quarantine).")
		fmt.Println("   │  • Modbus PLC Action: Writes Silo Climate Controller Reg 100 = 180 (18.0 °C).")
		fmt.Println("   │  • Awakening Flow: SystemCronJob fires after 30s -> Fryer configured to 178.5 °C.")
	} else {
		fmt.Printf("   ├─ ✅ OPTIMAL STARCH INTAKE (%.1f °C >= 8.0 °C):\n", finalTemp)
		fmt.Println("   │  • Model B & C Trigger: High starch integrity, low reducing sugars.")
		fmt.Println("   │  • Optical AI (llava-phi3 / CEL): Low sugar proxy C_RS <= 0.20 threshold.")
		fmt.Println("   │  • Direct Fryer Action: Immediate fry approved! No silo quarantine needed.")
		fmt.Println("   │  • Modbus PLC Action: Writes Fryer Oil Temp Reg 200 = 1814 (181.4 °C) & Belt Speed Reg 201 = 35 mm/s.")
	}
	fmt.Println("=================================================================")

	// 6. Connect to MQTT Broker and Publish
	var client mqtt.Client
	var connected bool
	var lastErr error

	brokerEndpoints := []string{}
	if *broker != "" {
		brokerEndpoints = append(brokerEndpoints, *broker)
	} else {
		brokerEndpoints = append(brokerEndpoints,
			fmt.Sprintf("ssl://%s:%d", *host, *port),
			fmt.Sprintf("tcp://%s:%d", *host, *port),
		)
	}

	for _, ep := range brokerEndpoints {
		opts := mqtt.NewClientOptions().
			AddBroker(ep).
			SetClientID(fmt.Sprintf("mobile-scanner-%d", time.Now().UnixNano())).
			SetUsername(*user).
			SetPassword(*pass).
			SetTLSConfig(&tls.Config{InsecureSkipVerify: true}).
			SetCleanSession(true).
			SetConnectTimeout(5 * time.Second)

		c := mqtt.NewClient(opts)
		token := c.Connect()
		if token.WaitTimeout(5*time.Second) && token.Error() == nil {
			client = c
			connected = true
			fmt.Printf("🔌 Connected to MQTT broker (%s)\n", ep)
			break
		}
		lastErr = token.Error()
	}

	if !connected {
		fmt.Fprintf(os.Stderr, "❌ Failed to connect to MQTT broker (%v): %v\n", brokerEndpoints, lastErr)
		os.Exit(1)
	}
	defer client.Disconnect(250)

	token := client.Publish("bindu/in", 1, false, payload)
	if !token.WaitTimeout(5 * time.Second) {
		fmt.Fprintf(os.Stderr, "❌ Timed out waiting for MQTT publish ACK on bindu/in\n")
		os.Exit(1)
	}
	if token.Error() != nil {
		fmt.Fprintf(os.Stderr, "❌ Failed to publish to bindu/in: %v\n", token.Error())
		os.Exit(1)
	}

	fmt.Printf("✅ Event successfully published to bindu/in ($id: %s)!\n\n", msg.ID)
}

func newInsecureHTTPClient(timeout time.Duration) *http.Client {
	return &http.Client{
		Timeout: timeout,
		Transport: &http.Transport{
			TLSClientConfig: &tls.Config{InsecureSkipVerify: true},
		},
	}
}

func requestBinduMediaURL(ctx context.Context, client *http.Client, rootURL, endpointPath, user, pass, provider, bucket, objectKey, ttl string) (string, error) {
	q := url.Values{}
	q.Set("provider", provider)
	q.Set("bucket", bucket)
	q.Set("key", objectKey)
	if ttl != "" {
		q.Set("ttl", ttl)
	}
	reqURL := fmt.Sprintf("%s%s?%s", strings.TrimRight(rootURL, "/"), endpointPath, q.Encode())

	reqCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()

	req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, reqURL, nil)
	if err != nil {
		return "", err
	}
	if user != "" {
		req.SetBasicAuth(user, pass)
	}

	resp, err := client.Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil {
		return "", err
	}
	if resp.StatusCode != http.StatusOK {
		return "", fmt.Errorf("HTTP %d from %s: %s", resp.StatusCode, endpointPath, strings.TrimSpace(string(body)))
	}

	var parsed struct {
		Success bool   `json:"success"`
		Message string `json:"message"`
		Details struct {
			URL string `json:"url"`
		} `json:"details"`
	}
	if err := json.Unmarshal(body, &parsed); err != nil {
		return "", fmt.Errorf("invalid JSON response from %s: %w", endpointPath, err)
	}
	if !parsed.Success || strings.TrimSpace(parsed.Details.URL) == "" {
		return "", fmt.Errorf("missing signed URL in %s response: %s", endpointPath, strings.TrimSpace(string(body)))
	}
	return parsed.Details.URL, nil
}

func uploadViaPresignedPUT(ctx context.Context, client *http.Client, putURL, contentType string, data []byte) error {
	reqCtx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()

	req, err := http.NewRequestWithContext(reqCtx, http.MethodPut, putURL, bytes.NewReader(data))
	if err != nil {
		return err
	}
	req.ContentLength = int64(len(data))
	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}

	resp, err := client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		body, _ := io.ReadAll(io.LimitReader(resp.Body, 4096))
		return fmt.Errorf("PUT status %d: %s", resp.StatusCode, strings.TrimSpace(string(body)))
	}
	return nil
}

func verifyViaBinduStorageResolve(ctx context.Context, client *http.Client, rootURL, user, pass, provider, bucket, objectKey string, expectedBytes []byte) error {
	var lastErr error
	for attempt := 1; attempt <= 5; attempt++ {
		getURL, err := requestBinduMediaURL(ctx, client, rootURL, "/api/v1/media/resolve", user, pass, provider, bucket, objectKey, "5m")
		if err != nil {
			lastErr = fmt.Errorf("resolve attempt %d: %w", attempt, err)
			time.Sleep(100 * time.Millisecond)
			continue
		}

		reqCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
		req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, getURL, nil)
		if err != nil {
			cancel()
			return err
		}
		resp, err := client.Do(req)
		if err != nil {
			cancel()
			lastErr = fmt.Errorf("GET resolved URL attempt %d: %w", attempt, err)
			time.Sleep(100 * time.Millisecond)
			continue
		}
		got, readErr := io.ReadAll(io.LimitReader(resp.Body, int64(len(expectedBytes))+1024))
		_ = resp.Body.Close()
		cancel()

		if resp.StatusCode != http.StatusOK || readErr != nil {
			lastErr = fmt.Errorf("GET resolved URL attempt %d returned HTTP %d (readErr=%v)", attempt, resp.StatusCode, readErr)
			time.Sleep(100 * time.Millisecond)
			continue
		}
		if !bytes.Equal(got, expectedBytes) {
			lastErr = fmt.Errorf("byte mismatch on attempt %d: got %d bytes, expected %d", attempt, len(got), len(expectedBytes))
			time.Sleep(100 * time.Millisecond)
			continue
		}
		return nil
	}
	return lastErr
}

func initDirectMinIOClient(s3Endpoint, accessKey, secretKey string) (*minio.Client, error) {
	u, err := url.Parse(s3Endpoint)
	if err != nil {
		return nil, fmt.Errorf("parse S3 endpoint URL: %w", err)
	}
	s3Host := u.Host
	if s3Host == "" {
		s3Host = u.Path
	}
	return minio.New(s3Host, &minio.Options{
		Creds:  credentials.NewStaticV4(accessKey, secretKey, ""),
		Secure: u.Scheme == "https",
	})
}

func ensureMinIOBucket(ctx context.Context, s3Endpoint, accessKey, secretKey, bucket string) error {
	c, err := initDirectMinIOClient(s3Endpoint, accessKey, secretKey)
	if err != nil {
		return err
	}
	return ensureMinIOBucketWithClient(ctx, c, bucket)
}

func ensureMinIOBucketWithClient(ctx context.Context, client *minio.Client, bucket string) error {
	exists, err := client.BucketExists(ctx, bucket)
	if err != nil {
		return err
	}
	if !exists {
		fmt.Printf("Bucket %q does not exist. Creating bucket in MinIO...\n", bucket)
		if err := client.MakeBucket(ctx, bucket, minio.MakeBucketOptions{}); err != nil {
			return err
		}
		fmt.Printf("Successfully created bucket %q in MinIO.\n", bucket)
	}
	return nil
}

func verifyMinIOObjectReadable(ctx context.Context, client *minio.Client, bucket, objectKey string, expectedBytes []byte) error {
	var lastErr error
	expectedSize := int64(len(expectedBytes))
	for attempt := 1; attempt <= 5; attempt++ {
		checkCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
		info, err := client.StatObject(checkCtx, bucket, objectKey, minio.StatObjectOptions{})
		if err != nil {
			cancel()
			lastErr = fmt.Errorf("stat attempt %d: %w", attempt, err)
			time.Sleep(100 * time.Millisecond)
			continue
		}
		if info.Size != expectedSize {
			cancel()
			lastErr = fmt.Errorf("size mismatch on attempt %d: got %d want %d", attempt, info.Size, expectedSize)
			time.Sleep(100 * time.Millisecond)
			continue
		}

		obj, getErr := client.GetObject(checkCtx, bucket, objectKey, minio.GetObjectOptions{})
		if getErr != nil {
			cancel()
			lastErr = fmt.Errorf("get attempt %d: %w", attempt, getErr)
			time.Sleep(100 * time.Millisecond)
			continue
		}
		readData, readErr := io.ReadAll(io.LimitReader(obj, expectedSize+1))
		_ = obj.Close()
		cancel()
		if readErr != nil || !bytes.Equal(readData, expectedBytes) {
			lastErr = fmt.Errorf("readback attempt %d failed (bytes=%d, err=%v)", attempt, len(readData), readErr)
			time.Sleep(100 * time.Millisecond)
			continue
		}
		return nil
	}
	return lastErr
}
