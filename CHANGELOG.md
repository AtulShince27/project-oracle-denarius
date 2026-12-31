# Changelog

## [0.6.0](https://github.com/AtulShince27/project-oracle-denarius/compare/v0.5.0...v0.6.0) (2026-12-31)


### Features

* **quant:** adjusted Indian share prices, and the corporate actions NSE's files miss ([#42](https://github.com/AtulShince27/project-oracle-denarius/issues/42)) ([feca9f7](https://github.com/AtulShince27/project-oracle-denarius/commit/feca9f78c2958ada6cba294c818812afa9735ee9))

## [0.5.0](https://github.com/AtulShince27/project-oracle-denarius/compare/v0.4.0...v0.5.0) (2026-12-30)


### Features

* **quant:** build the corporate-actions table from NSE's daily files ([e5227c4](https://github.com/AtulShince27/project-oracle-denarius/commit/e5227c49249d315888923f2a037fd6b8b974be92))
* **quant:** build the corporate-actions table from NSE's daily files ([4470eb8](https://github.com/AtulShince27/project-oracle-denarius/commit/4470eb84353ad524ff55a32643a62e5e603dfbe1))
* **quant:** keep the Nifty 50 price and total-return benchmark in the lake ([40f0a4b](https://github.com/AtulShince27/project-oracle-denarius/commit/40f0a4b1a1d18049605bb968d93895f8be16bfac))
* **quant:** keep the Nifty 50 price and total-return benchmark in the lake ([#36](https://github.com/AtulShince27/project-oracle-denarius/issues/36)) ([ade4c6f](https://github.com/AtulShince27/project-oracle-denarius/commit/ade4c6f4c4dbecfba8bd2c3ee0bb9c953c0fb7a7))
* **quant:** keep the Nifty 50's members by date in the lake ([#38](https://github.com/AtulShince27/project-oracle-denarius/issues/38)) ([22be45d](https://github.com/AtulShince27/project-oracle-denarius/commit/22be45d797287e7d7f7012b8cc11dc8314474313))


### Bug Fixes

* **quant:** harden the benchmark after review ([b217e80](https://github.com/AtulShince27/project-oracle-denarius/commit/b217e8068c039ae010d4c94f530226cb19203e71))
* **quant:** send every unknown word, late notice and missing file to review or retry ([6d74fe8](https://github.com/AtulShince27/project-oracle-denarius/commit/6d74fe87222c719082d79968d4c24e515a2a0cce))

## [0.4.0](https://github.com/AtulShince27/project-oracle-denarius/compare/v0.3.0...v0.4.0) (2026-12-30)


### Features

* **infra:** start the NSE update on the minute from a Cloudflare Worker ([#31](https://github.com/AtulShince27/project-oracle-denarius/issues/31)) ([d0f6fce](https://github.com/AtulShince27/project-oracle-denarius/commit/d0f6fced55af741cadb65fad1c6185f9306e7585))
* **quant:** keep NSE's daily PR files from 2010 in raw/ ([#29](https://github.com/AtulShince27/project-oracle-denarius/issues/29)) ([316a1e7](https://github.com/AtulShince27/project-oracle-denarius/commit/316a1e782c2573a25b61cde91361d833a9ade885))


### Bug Fixes

* **quant:** add NSE's 2027 trading holidays ([#30](https://github.com/AtulShince27/project-oracle-denarius/issues/30)) ([10720e6](https://github.com/AtulShince27/project-oracle-denarius/commit/10720e69878138552aff0b2559aa43c01a7f8c2a))
* **quant:** add NSE's special weekend sessions and leave out every Muhurat session ([#28](https://github.com/AtulShince27/project-oracle-denarius/issues/28)) ([fc48eeb](https://github.com/AtulShince27/project-oracle-denarius/commit/fc48eeb48f2c95ef3905a32047aaaa6d4715861d))

## [0.3.0](https://github.com/AtulShince27/project-oracle-denarius/compare/v0.2.0...v0.3.0) (2026-12-13)


### Features

* **lake:** run the NSE update every weekday evening and check holidays monthly ([#24](https://github.com/AtulShince27/project-oracle-denarius/issues/24)) ([d496ef9](https://github.com/AtulShince27/project-oracle-denarius/commit/d496ef9f36d9320cf5914b52aed92b8fc10db493))

## [0.2.0](https://github.com/AtulShince27/project-oracle-denarius/compare/v0.1.0...v0.2.0) (2026-12-12)


### Features

* **lake:** add NSE bhavcopy downloader, raw storage and download probe ([#11](https://github.com/AtulShince27/project-oracle-denarius/issues/11)) ([c95e570](https://github.com/AtulShince27/project-oracle-denarius/commit/c95e57085e9c33812d33dc214c2563718cca51de))
* **lake:** build the NSE instruments table with owner overrides ([#16](https://github.com/AtulShince27/project-oracle-denarius/issues/16)) ([5ac39ef](https://github.com/AtulShince27/project-oracle-denarius/commit/5ac39efd481514fe51a9c3fd89aa29f0742e4d39))
* **lake:** fail a clean year only when over 0.5% of its rows are quarantined ([#17](https://github.com/AtulShince27/project-oracle-denarius/issues/17)) ([1aee9ec](https://github.com/AtulShince27/project-oracle-denarius/commit/1aee9ec07e236297e4c3e04018b982c2e06f0433))
* **lake:** give each NSE company one stable id across renames and ISIN changes ([#13](https://github.com/AtulShince27/project-oracle-denarius/issues/13)) ([4cf9a9d](https://github.com/AtulShince27/project-oracle-denarius/commit/4cf9a9dc7530f94bb79e629dc11e3651712eb9b5))
* **lake:** link split pauses and three ETF renames in the NSE instruments table ([#20](https://github.com/AtulShince27/project-oracle-denarius/issues/20)) ([cdc3673](https://github.com/AtulShince27/project-oracle-denarius/commit/cdc3673b8c083f4bf04b2ef5febcfbd755f82a5e))
* **lake:** read both NSE bhavcopy formats into one typed table ([#12](https://github.com/AtulShince27/project-oracle-denarius/issues/12)) ([4b5133e](https://github.com/AtulShince27/project-oracle-denarius/commit/4b5133e3691d72f5c86cd74fa4877664f16e3826))
* **lake:** rebuild NSE clean prices a year at a time ([#14](https://github.com/AtulShince27/project-oracle-denarius/issues/14)) ([457e76c](https://github.com/AtulShince27/project-oracle-denarius/commit/457e76c2000110c0d1b164f281691ad03c79e729))


### Bug Fixes

* **lake:** leave Diwali Muhurat sessions out of the NSE calendar check ([#19](https://github.com/AtulShince27/project-oracle-denarius/issues/19)) ([db81db9](https://github.com/AtulShince27/project-oracle-denarius/commit/db81db96d76074aa1c842170efa3f89db66e95c5))
* **lake:** read NSE's re-issued CM files and correct the 2013 Muharram holiday ([#18](https://github.com/AtulShince27/project-oracle-denarius/issues/18)) ([9e750fa](https://github.com/AtulShince27/project-oracle-denarius/commit/9e750faeb3aa9967b20417f50ea0cac12548068d))

## 0.1.0 (2026-12-11)


### Features

* **lake:** add R2 lake foundations, connection check and app database ([cec62fa](https://github.com/AtulShince27/project-oracle-denarius/commit/cec62fa38a9db6724f759a15b71f7625520294c0))
* **lake:** add R2 lake foundations, connection check and app database ([46ecc36](https://github.com/AtulShince27/project-oracle-denarius/commit/46ecc36fb6f87ab4fb171890c76debd410f6bc7e))


### Bug Fixes

* **lake:** address review findings on calendars, errors and logging ([03d50a8](https://github.com/AtulShince27/project-oracle-denarius/commit/03d50a8e3286c53d70405111e2d9a6f828e5339c))
* **lake:** clearer log wording for storage steps and refused probes ([45e7d8c](https://github.com/AtulShince27/project-oracle-denarius/commit/45e7d8cceb331c41b5662e7bb2851f591e45c587))
* **lake:** clearer log wording for storage steps and refused probes ([ba3c7ba](https://github.com/AtulShince27/project-oracle-denarius/commit/ba3c7bab338f7f6d2c47ac0cb3e7bd11d51171b9))
* **release:** start first release at 0.1.0 instead of 1.0.0 ([3e2ab20](https://github.com/AtulShince27/project-oracle-denarius/commit/3e2ab20eaeaaecf5629c3b8883cf9431e3710743))
* **release:** start first release at 0.1.0 instead of 1.0.0 ([929bd9e](https://github.com/AtulShince27/project-oracle-denarius/commit/929bd9ed9d543c50e9457c7366c829d5420754bb))
