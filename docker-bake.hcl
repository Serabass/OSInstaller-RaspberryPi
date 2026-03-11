# docker buildx bake -f docker-bake.hcl          # build, load image locally
# docker buildx bake -f docker-bake.hcl --push   # build and push to reg.home.local
# Docker Hub (cache in registry): bake dockerhub --push, first time: bake dockerhub-first --push
# Remote BuildKit (no local load): .\scripts\bake-remote.ps1 dockerhub-rpi
# On RPi add "insecure-registries": ["reg.home.local"] to daemon.json.

group "default" {
  targets = ["install-appliance"]
}

variable "REGISTRY" {
  default = "reg.home.local"
}

variable "IMAGE_NAME" {
  default = "install-appliance"
}

variable "TAG" {
  default = "latest"
}

variable "DOCKERHUB_USER" {
  default = "serabass"
}

# Cache in registry (same as image registry). Use buildcache tag for layer cache.
variable "CACHE_REF" {
  default = "${REGISTRY}/${IMAGE_NAME}:buildcache"
}

# amd64 = dev/CI, arm64 = Raspberry Pi
variable "PLATFORMS" {
  default = ["linux/amd64", "linux/arm64"]
}

target "install-appliance" {
  context    = "."
  dockerfile = "Dockerfile"
  platforms  = PLATFORMS
  tags       = ["${REGISTRY}/${IMAGE_NAME}:${TAG}"]
  output     = ["type=image", "type=registry"]
  cache-from = ["type=registry,ref=${CACHE_REF}"]
  cache-to   = ["type=registry,ref=${CACHE_REF},mode=max"]
}

# First run or when buildcache does not exist yet: bake first --push
group "first" {
  targets = ["install-appliance-nocache"]
}

target "install-appliance-nocache" {
  inherits   = ["install-appliance"]
  cache-from = []
}

# For RPi: build arm64 only (no cache), push to registry, then run. Use: bake rpi --push
group "rpi" {
  targets = ["install-appliance-rpi"]
}

target "install-appliance-rpi" {
  inherits   = ["install-appliance-nocache"]
  platforms  = ["linux/arm64"]
}

# Push to Docker Hub (public). Cache in same repo: buildcache tag.
# Usage: bake dockerhub --push
# First time (no cache yet): bake dockerhub-first --push
group "dockerhub" {
  targets = ["install-appliance-dockerhub"]
}

variable "DOCKERHUB_CACHE_REF" {
  default = "docker.io/${DOCKERHUB_USER}/install-appliance:buildcache"
}

target "install-appliance-dockerhub" {
  context    = "."
  dockerfile = "Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  tags       = ["docker.io/${DOCKERHUB_USER}/install-appliance:${TAG}"]
  output     = ["type=registry"]
  cache-from = ["type=registry,ref=${DOCKERHUB_CACHE_REF}"]
  cache-to   = ["type=registry,ref=${DOCKERHUB_CACHE_REF},mode=max"]
}

# First push to Docker Hub when buildcache does not exist yet
group "dockerhub-first" {
  targets = ["install-appliance-dockerhub-nocache"]
}

target "install-appliance-dockerhub-nocache" {
  inherits   = ["install-appliance-dockerhub"]
  cache-from = []
}

# RPi only: arm64 image to Docker Hub (uses same registry cache).
# Usage: bake dockerhub-rpi --push
group "dockerhub-rpi" {
  targets = ["install-appliance-dockerhub-rpi"]
}

target "install-appliance-dockerhub-rpi" {
  inherits   = ["install-appliance-dockerhub"]
  platforms  = ["linux/arm64"]
}
