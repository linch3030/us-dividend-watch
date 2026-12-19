# GitHub Pages setup

1. Push this folder to the `main` branch of the `us-dividend-watch` repository. The repository can be private if your GitHub plan supports Pages from private repositories; GitHub Free personal accounts need a public repository for Pages.
2. The published website is public even when its repository is private. To restrict website access, GitHub requires GitHub Enterprise Cloud.
3. In the repository, open **Settings → Pages** and choose **GitHub Actions** as the build and deployment source.
4. Open **Actions** and enable workflows if GitHub prompts you.
5. Run **Update dividends and publish site** once with **Run workflow**. The first run downloads recent dividend events and deploys the page.
6. Open **Settings → Pages** to find the published URL.

The workflow is scheduled for Tuesday, Wednesday, Thursday, and Friday at 14:00 UTC (22:00 Taiwan time). GitHub may delay scheduled jobs. It updates `data/dividends.json` with up to five years of dividend history and prices. Dividend data uses issuer sources for GOOY, NVDY, YMAX, YQQQ, USOY, IWMY, QDTE, and PFF when available, with Yahoo Finance as the fallback; prices and other symbols use Yahoo Finance's unofficial chart endpoint. It then deploys the page. A failed data request fails the update job; the deploy job still publishes the last successful data.

To add a ticker to the **automatic** watchlist, add its symbol to `data/watchlist.json` and push the change to `main`. The page's add/remove controls only change that browser's local list; they do not update the public repository. Dividend records entered manually are also local to that browser.

This site is for organizing public information only, not investment advice. Third-party sources and the Yahoo Finance endpoint may change or become unavailable.
