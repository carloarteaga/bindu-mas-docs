module bindu-plugin/bindu-edge-cv-plugin

go 1.26.0

require (
	bindunet v0.0.0
	github.com/vladimirvivien/go4vl v0.3.0
	github.com/yalue/onnxruntime_go v1.27.0
)

require golang.org/x/sys v0.48.0 // indirect

replace bindunet => ../../../../..
