# Capacity Max (Interoperability and Advantage)

Motorola's control-channel trunking, described by Motorola as based on ETSI DMR Tier III *(to confirm)*.

- **Interoperability** (the owner's goal name): how far a radio that speaks standard ETSI Tier III only (upstream's
  engine) can register and work on a Capacity Max system. Questions: does its control channel use standard FID 0
  CSBKs and the standard CRC and framing? Which features need vendor PDUs? Is third-party radio access a licensed or
  configured option on the system side?
- **Advantage** (the owner's goal name): the vendor-specific feature set beyond the standard. Its official definition
  and scope must be taken from Motorola's public documentation first (phase 1.4). Feasibility is open, and it may
  depend on proprietary signalling or authentication that a clean-room project can't reproduce.
- **Upstream:** the standard Tier III part only. Upstream's `ham-trunking.md` targets standard Tier III ham systems,
  not Capacity Max.
- **Test path:** recordings of an authorised Capacity Max system through upstream's `t3SiteTest` and `t3ReplayTest`
  show directly whether the standard engine camps (ROADMAP 2.2, 2.3).
