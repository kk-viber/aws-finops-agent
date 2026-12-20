resource "aws_instance" "api_server" {
  ami           = var.ami_id
  instance_type = "m5.xlarge"

  tags = {
    Name          = "api-server"
    owner         = "platform"
    "cost-center" = "cc-100"
  }
}

resource "aws_instance" "batch_worker" {
  ami           = var.ami_id
  instance_type = "c4.xlarge"

  tags = {
    Name          = "batch-worker"
    owner         = "data"
    "cost-center" = "cc-200"
  }
}

resource "aws_instance" "jenkins_old" {
  ami           = var.ami_id
  instance_type = "t2.medium"

  tags = {
    Name  = "jenkins-old"
    owner = "platform"
  }
}

resource "aws_instance" "web_1" {
  ami           = var.ami_id
  instance_type = "t3.small"

  tags = {
    Name          = "web-1"
    "cost-center" = "cc-300"
  }
}
