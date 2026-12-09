---
sidebar_position: 1
---

# Installation

Get started with QuantRig by following these simple installation steps.

## Prerequisites

Before installing the framework, ensure you have:

- **Python 3.10+** installed on your system
- **pip** (Python package installer)
- **git** (for cloning repositories)

## Installation Options

### Option 1: Install from PyPI (Recommended)

Install the latest stable version from PyPI:

```bash
pip install quantrig
```

This installs the core framework with [CCXT](https://github.com/ccxt/ccxt) support.

### Migrating from Investing Algorithm Framework

The distribution and primary import package are now named `quantrig`.
Remove the old distribution before installing QuantRig so that two
distributions do not own the same compatibility files:

```bash
pip uninstall investing-algorithm-framework
pip install quantrig
```

Update your dependency files to use `quantrig`, change Python imports to
`from quantrig import ...`, and use the `quantrig` command.
The old `investing_algorithm_framework` imports (including submodules) and
`investing-algorithm-framework` command remain supported with deprecation
warnings throughout v9. Removal is scheduled for v10, not v9.1.
Both import paths share the same modules and classes, so applications can
migrate imports gradually. Configure framework logging under `quantrig`.

The old PyPI distribution does not automatically install QuantRig; a separate
compatibility release would be needed for that. Existing GitHub repository
and hosted documentation URLs are unchanged.

### Optional Data Provider Extras

The framework supports additional data providers that can be installed as optional extras:

```bash
# Yahoo Finance (stocks, ETFs, indices — free, no API key)
pip install quantrig[yahoo]

# Alpha Vantage (stocks, forex, crypto — free API key required)
pip install quantrig[alpha_vantage]

# Polygon.io (US stocks, options, forex, crypto — API key required)
pip install quantrig[polygon]

# Install all optional data providers at once
pip install quantrig[all]
```

You can combine multiple extras:

```bash
pip install quantrig[yahoo,polygon]
```

## Deployment

If you plan to deploy your bot to AWS Lambda or Azure Functions (see [How to deploy a trading bot](deployment)), install the extra matching your target platform. These pull in the SDKs needed for the corresponding `StateHandler` (e.g. `AWSS3StorageStateHandler`, `AzureBlobStorageStateHandler`) and the `iaf deploy-*` CLI commands:

```bash
# AWS Lambda (S3-backed state storage)
pip install quantrig[aws]

# Azure Functions (Blob Storage-backed state storage)
pip install quantrig[azure]
```

These can also be combined with data provider extras, e.g. `quantrig[aws,yahoo]`.

### Option 2: Install from Source

For the latest development version, install directly from GitHub:

```bash
pip install git+https://github.com/coding-kitties/investing-algorithm-framework.git
```

### Option 3: Development Installation

If you plan to contribute to the framework:

1. **Clone the repository:**
   ```bash
   git clone https://github.com/coding-kitties/investing-algorithm-framework.git quantrig
   cd quantrig
   ```

2. **Install in development mode:**
   ```bash
   pip install -e .
   ```

## Managed Platforms

[![Finterion Platform logo](/img/finterion-light.png)](https://finterion.com)

The framework can be run locally or deployed to infrastructure you manage.
There are also platforms that support the full lifecycle of applications built
with the QuantRig.

[Finterion Platform](https://finterion.com) provides managed tooling for:

- Integrating applications built with the QuantRig
- Uploading and storing backtests in the
   [Open Backtest Format](https://github.com/Quant-Commons/Open-Backtest-Format)
- Advanced analytics and reporting of backtests
- Analyzing CAGR, Sharpe ratio, drawdown, alpha, stability, consistency, and
   walk-forward/out-of-sample performance
- Connecting supported exchanges and brokers across crypto and traditional
   markets
- Publishing research, sharing results, and discussing implementations with
   the quantitative trading community
- Live deployments of trading applications in paper and live trading environments

Finterion is optional. The open-source framework remains fully usable on its
own, while Finterion provides advanced features and a managed path for teams
and individuals.

## Next Steps

Once installation is complete, proceed to [Application Setup](application-setup) to create your first trading application!
