terraform {
  backend "gcs" {
    bucket = "project-9edc51ae-d31c-413c-a21-tfstate"
    prefix = "ecommerce-data-platform/dev"
  }
}
