<h1 align="center">Data providers</h1>
<p align="center">
  Explore data integrations for your strategies and see who maintains each one.
</p>

## Core data providers

**Maintained by the framework team.** We keep these integrations compatible
with new framework releases and fix compatibility issues as they arise.

[![Become our first data partner. Provide historical or live market data. Get in touch on the forum or email us at codingkitties@gmail.com.](../../static/sponsors/data-provider-invitation.svg)](https://finterion.com/community/forum)


## Default Data Providers

By default, the framework includes adapters for popular data sources like CCXT and Yahoo Finance. Explore the built-in adapters for [CCXT](../../investing_algorithm_framework/infrastructure/data_providers/ccxt.py)
and [Yahoo Finance](../../investing_algorithm_framework/infrastructure/data_providers/yahoo.py).


## External providers

**Maintained by the community.** Contributors update these integrations
when a provider's API or the framework changes. Check compatibility with
your framework version before using an example in a live strategy.

| Provider | Data | Getting started |
| :--- | :--- | :--- |
| **AssetFeed** | Daily Bitcoin sentiment and mentions combined with RSI | [Setup and backtest](./asset_feed/) |

> **Where support begins and ends:** The core team maintains the
> [JSON URL adapter](../../investing_algorithm_framework/infrastructure/data_providers/json_url.py).
> The community maintains the AssetFeed example that uses it.