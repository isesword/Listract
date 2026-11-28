package listextract

import "embed"

// Embedded models make a Go binary self-contained: callers do not need to
// download or mount a separate model directory.
//
//go:embed model/*.json
var embeddedModels embed.FS

const embeddedModelDir = "model"

// LoadEmbedded loads the JSON models compiled into the package.
func LoadEmbedded() (*Extractor, error) {
	return loadExtractorFS(embeddedModels, embeddedModelDir)
}
