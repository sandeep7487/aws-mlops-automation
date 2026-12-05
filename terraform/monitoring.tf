resource "aws_cloudwatch_metric_alarm" "errors" {
  alarm_name          = "${var.project}-model-errors"
  namespace           = "AWS/SageMaker"
  metric_name         = "Invocation5XXErrors"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 2
  period              = 60
  statistic           = "Sum"
  threshold           = 1
  treat_missing_data  = "notBreaching"
  dimensions          = { EndpointName = local.endpoint, VariantName = "AllTraffic" }
}
resource "aws_cloudwatch_metric_alarm" "latency" {
  alarm_name          = "${var.project}-model-latency"
  namespace           = "AWS/SageMaker"
  metric_name         = "ModelLatency"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  period              = 60
  extended_statistic  = "p95"
  threshold           = 500000
  treat_missing_data  = "notBreaching"
  dimensions          = { EndpointName = local.endpoint, VariantName = "AllTraffic" }
}
