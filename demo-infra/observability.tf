resource "aws_cloudwatch_log_group" "etl_nightly" {
  name = "/aws/lambda/etl-nightly"
}

resource "aws_cloudwatch_log_group" "web" {
  name              = "/app/web"
  retention_in_days = 30
}
