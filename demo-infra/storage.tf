resource "aws_ebs_volume" "batch_data" {
  availability_zone = "${var.region}a"
  size              = 500
  type              = "gp2"

  tags = {
    Name          = "batch-data"
    owner         = "data"
    "cost-center" = "cc-200"
  }
}

resource "aws_ebs_volume" "jenkins_home" {
  availability_zone = "${var.region}a"
  size              = 100
  type              = "gp2"

  tags = {
    Name          = "jenkins-home"
    owner         = "platform"
    "cost-center" = "cc-100"
  }
}

resource "aws_ebs_volume" "old_db_backup" {
  availability_zone = "${var.region}a"
  size              = 750
  type              = "gp2"

  tags = {
    Name          = "old-db-backup"
    owner         = "data"
    "cost-center" = "cc-200"
  }
}

resource "aws_s3_bucket" "logs" {
  bucket = "demo-sandbox-logs"
}

resource "aws_s3_bucket" "assets" {
  bucket = "demo-sandbox-assets"
}
