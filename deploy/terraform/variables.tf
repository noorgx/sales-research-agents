variable "region" {
  type    = string
  default = "us-east-1"
}
variable "env" {
  type    = string
  default = "prod"
}
variable "image_api" {
  description = "API and worker image"
  type        = string
}
variable "image_web" {
  description = "Review screen image (nginx)"
  type        = string
}
variable "certificate_arn" {
  type = string
}
variable "worker_count" {
  type    = number
  default = 1
}
