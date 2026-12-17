# Contributing

1. Fork the repository and create a branch from `main`.
2. Run the checks locally before opening a pull request:
   ```bash
   pytest tests/ -v
   flake8 app/ controller/ tests/ --max-line-length=135 --extend-ignore=E501,E203,W503
   kubectl kustomize k8s/base/ > /dev/null
   ```
3. Keep changes focused and describe what you changed and how you tested it in the pull request.
