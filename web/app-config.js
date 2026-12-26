window.APP = {
  title: "AWS FinOps Agent",
  pitch: "A read-only AWS cost audit that finds waste, estimates the monthly saving and drafts each fix as a Terraform pull request.",
  repo: "https://github.com/kk-viber/aws-finops-agent",
  accent: "#0b0b0c",
  module: "finops_agent.web",
  entry: "run_files",
  inputs: [
    {id: "snapshot", label: "Account snapshots (JSON)", required: true, multiple: true, help: "One file per region.  Make them with: finops-agent audit --live --save-snapshot. The browser never connects to AWS."},
    {id: "prices", label: "Price overrides (optional)", help: "JSON with your own prices, if they differ from list prices."}
  ]
};
