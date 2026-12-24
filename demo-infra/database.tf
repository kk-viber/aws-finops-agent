resource "aws_db_instance" "orders" {
  identifier          = "orders-db"
  engine              = "postgres"
  instance_class      = "db.m4.large"
  allocated_storage   = 100
  multi_az            = true
  skip_final_snapshot = false
}

resource "aws_db_instance" "reports" {
  identifier          = "reports-db"
  engine              = "mysql"
  instance_class      = "db.m5.large"
  allocated_storage   = 50
  skip_final_snapshot = false
}
