# DMR Tier II (conventional): keep it working

- **Standard:** ETSI TS 102 361-1 (air interface), -2 (voice and generic services), -3 (packet data).
- **Upstream:** simplex, repeater, MMDVM SFR, roaming, voice, data, text. On the DM-32UV, FM and DMR voice both ways
  are checked on air (upstream README, "Radios and status").
- **Our job:** a regression set, so trunking work never breaks conventional DMR. Candidates in upstream
  `tests/host`: `dmrFecTest`, `dmrRxChainTest`, `dmrCallTest`, `dmrDataTest`, `dmrDataServiceTest`, `hrc6000DmrTest`,
  `radioCoreTest` (ROADMAP 1.1).
- **Open:** pick the set, and record its baseline at the pin.
