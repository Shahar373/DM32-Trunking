# DMR Tier III PDU bit layouts — clean-room extraction from ETSI text only

Sources (text extractions of the official PDFs; no implementation code consulted):
- [361-4] ETSI TS 102 361-4 V1.12.1 (2023-07) — `ts_10236104v011201p.txt` (cross-checked where noted against the PDF via `pdftotext -raw`, and against V1.8.1 text)
- [361-1] ETSI TS 102 361-1 V2.7.1 (2026-05) — `ts361-1.txt`

Conventions
- Offsets are bit indices into the 80-bit (10-octet) CSBK/MBC payload, 0 = octet 0 bit 7 (MSB), 79 = octet 9 bit 0. Transmission order is MSB first. The 16-bit CRC (octets 10-11) follows and is not counted.
- In the ETSI text a trailing subscript "2" means binary: "11 0000₂" is written in the extraction as `11 00002`. Values below are written as binary with a `b` prefix plus decimal/hex.
- Every table below sums to 80 bits (checked by hand) unless stated otherwise.

---------------------------------------------------------------------

## 0. Common CSBK / MBC header (octets 0-1)

[361-1] Figure 7.8 (CSBK message structure, clause 7.2), Figure 7.11 (MBC header, clause 7.4). [361-4] each PDU clause: "Octets 0 and 1 ... conforms to the LC format structure as defined in figure 7.1 in ETSI TS 102 361-1 with the CSBKO replacing the FLCO".

| field | bits | offset | values / notes | source |
|---|---|---|---|---|
| LB (Last Block) | 1 | 0 | 1 for single-block CSBK; 0 for an MBC header; 1 in the MBC last block | [361-1] Fig 7.8, 7.11-7.13; [361-4] tables 7.9 etc. |
| PF (Protect Flag) | 1 | 1 | 0 ([361-4] Table 7.90: "0₂ Defined in TS 102 361-1") | [361-4] 7.2.29 Table 7.90 |
| CSBKO | 6 | 2-7 | see section 7 | [361-4] Annex B.1 Table B.1 |
| FID | 8 | 8-15 | 0000 0000₂ = 0x00 for every standard PDU here | [361-4] each PDU table |

MBC continuation / last block: octet 0 bit 7 = LB only in [361-1] Fig 7.12/7.13; the [361-4] appended-block tables (CG_AP etc.) define bits 1-7 as PF + CSBKO (copied from the header).

---------------------------------------------------------------------

## 1. C_ALOHA — [361-4] 7.1.1.1.4, Table 7.19

CSBK only. CSBKO = 01 1001₂ = 25 = 0x19.

| field | bits | offset | values / notes | source |
|---|---|---|---|---|
| LB | 1 | 0 | 1 | T7.19 |
| PF | 1 | 1 | | T7.19 |
| CSBKO | 6 | 2-7 | 01 1001₂ (25) | T7.19, B.1 |
| FID | 8 | 8-15 | 0x00 | T7.19 |
| Reserved | 1 | 16 | 0 | T7.19 |
| TSCCAS | 1 | 17 | 0 = TSCC not currently supporting a TSCCAS; 1 = supporting | T7.19 |
| Site Timeslot Synchronization | 1 | 18 | 0 = not TS-synchronized; 1 = TSCC and all payload channels timeslot synchronized | T7.19, 7.2.35 T7.96 |
| Version | 3 | 19-21 | 000 = up to V1.5.1; 001 = V1.6.1; 010 = V1.7.1/1.8.1/1.9.1/1.9.2; 011 = V1.10.1; 100 = V1.11.1; 101-111 reserved (note: V1.12.1 text lists no code for 1.12.1 itself) | 7.2.32 T7.93 |
| Offset | 1 | 22 | 0 = TSCC uses aligned timing; 1 = offset timing | T7.19 |
| Active_Connection | 1 | 23 | 0 = TS has no network connection; 1 = has connection | T7.19, 7.2.10 T7.47 |
| Mask | 5 | 24-28 | 0..24 decimal | 7.2.1 T7.35 |
| Service_Function | 2 | 29-30 | 00 all services; 01 services needing payload channel + registration; 10 services not needing payload channel + registration; 11 registration only | 7.2.2 T7.36 |
| NRand_Wait | 4 | 31-34 | 0..15 → wait 0..13 TDMA frames (value = frames), 14 → 15 frames, 15 → 24 frames | 7.2.3 T7.37 |
| Reg | 1 | 35 | 1 = MS must register before becoming active | 7.2.4 T7.38 |
| Backoff | 4 | 36-39 | 0 reserved; 1..15 → 1,2,3,4,5,8,11,15,20,26,33,41,50,70,100 TDMA frames | 7.2.5 T7.39 |
| System Identity Code (C_SYScode) | 16 | 40-55 | full 16-bit C_SYScode incl. PAR (see section 6) | 7.2.6 T7.40 |
| MS Address | 24 | 56-79 | MS individual address | T7.19 |

Sum: 16+1+1+1+3+1+1+5+2+4+1+4+16+24 = 80. Confident.

---------------------------------------------------------------------

## 2. C_BCAST — [361-4] 7.1.1.1.5.0, Table 7.20

CSBKO = 10 1000₂ = 40 = 0x28. CSBK, or MBC header (LB=0) + BC_AP continuation.

| field | bits | offset | values / notes | source |
|---|---|---|---|---|
| LB | 1 | 0 | 1 CSBK / 0 MBC header | T7.20 |
| PF | 1 | 1 | | T7.20 |
| CSBKO | 6 | 2-7 | 10 1000₂ (40) | T7.20 |
| FID | 8 | 8-15 | 0x00 | T7.20 |
| Announcement_Type | 5 | 16-20 | see below | T7.20, 7.2.19 T7.68 |
| Broadcast_Parms1 | 14 | 21-34 | per type | T7.20 |
| Reg | 1 | 35 | | T7.20 |
| Backoff | 4 | 36-39 | | T7.20 |
| System Identity Code | 16 | 40-55 | C_SYScode of this TSCC | T7.20 |
| Broadcast_Parms2 | 24 | 56-79 | per type | T7.20 |

Announcement_Type values (Table 7.68): 0 Ann_WD_TSCC; 1 CallTimer_Parms; 2 Vote_Now; 3 Local_Time; 4 MassReg; 5 Chan_Freq; 6 Adjacent_Site; 7 Gen_Site_Params; 8-29 reserved; 30, 31 manufacturer specific.

### 2a. Ann_WD_TSCC (type 0) — 7.2.19.1, Table 7.69

| field | bits | offset | values / notes |
|---|---|---|---|
| Reserved | 4 | 21-24 | 0 |
| Colour Code CH_1 | 4 | 25-28 | default 0000 (0 when withdrawing) |
| Colour Code CH_2 | 4 | 29-32 | default 0000 |
| AW_FLAG1 | 1 | 33 | 0 = add BCAST_CH1 to hunt list; 1 = withdraw |
| AW_FLAG2 | 1 | 34 | 0 = add BCAST_CH2; 1 = withdraw |
| BCAST_CH1 | 12 | 56-67 | CHNULL (0) or logical physical channel number |
| BCAST_CH2 | 12 | 68-79 | CHNULL or LPCN |

Text: one TSCC only → BCAST_CH2 = CHNULL, CC CH_2 = 0. If absolute frequency is needed, sent as MBC header + BC_AP (one TSCC). The text says "parameters are specified by table 7.103" for that case — Table 7.103 is actually the CdefParms table, so this sentence is a document cross-reference oddity; header layout presumably remains Table 7.69 (ambiguous; the text does not state what BCAST_CH1 holds in MBC form — likely 0xFFF by analogy with grants, but not stated).

### 2b. CallTimer_Parms (type 1) — 7.2.19.2, Table 7.70 (bonus)

| field | bits | offset | notes |
|---|---|---|---|
| T_EMERG_TIMER | 9 | 21-29 | 0 = MS internal; 1-510; 511 = infinity |
| T_PACKET_TIMER | 5 | 30-34 | 0 internal; 1-30; 31 infinity |
| T_MS-MS_TIMER | 12 | 56-67 | 0 internal; 1-4094; 4095 infinity |
| T_MS-LINE_TIMER | 12 | 68-79 | 0 internal; 1-4094; 4095 infinity |

### 2c. Vote_Now (type 2) — 7.2.19.3, Table 7.71

| field | bits | offset | notes |
|---|---|---|---|
| Parms1: SYScode MS 14 bits | 14 | 21-34 | most significant 14 bits of C_SYScode of TSCC being assessed (i.e. C_SYScode >> 2; MODEL+NET+SITE) |
| Active_Connection info available | 1 | 56 | 1 = following bit valid |
| Active_Connection | 1 | 57 | |
| Confirmed channel priority | 3 | 58-60 | |
| Adjacent channel priority | 3 | 61-63 | |
| Reserved | 4 | 64-67 | 0000 |
| CH_VOTE | 12 | 68-79 | 0 invalid; 1..0xFFE LPCN; 0xFFF → MBC with VN_AP continuation (7.2.19.3.1, Table 7.72, same layout as CG_AP) |

### 2d. Local_Time (type 3) — 7.2.19.4, Table 7.73 (bonus)

Parms1 (21-34): B_DAY 5 (21-25), B_MONTH 4 (26-29), UTC_OFFSET 4 (30-33; 0-14, 1111 = not broadcast), UTC_OFFSET_SIGN 1 (34; 0 local leads UTC, 1 lags). Parms2 (56-79): B_HOURS 5 (56-60), B_MINS 6 (61-66), B_SECS 6 (67-72), DAYOF_WEEK 3 (73-75; 1=Sunday..7=Saturday, 0 n/a), UTC_OFFSET_FR 2 (76-77; 00 none, 01 +15 min, 10 +30, 11 +45), Reserved 2 (78-79). The "Broadcast Parms 1/2" row labels are scrambled in the extraction; split inferred from the 14/24 widths (5+4+4+1=14, 5+6+6+3+2+2=24). Medium confidence.

### 2e. MassReg (type 4) — 7.2.19.5, Table 7.76

| field | bits | offset | notes |
|---|---|---|---|
| Reserved | 5 | 21-25 | 0 0000 |
| Reg_Window | 4 | 26-29 | 0 cancel; 1..15 → 0.5,1,2,5,10,20,30,100,300,1000,3000,10000,30000,100000,200000 s (T7.77) |
| Aloha Mask | 5 | 30-34 | |
| Address | 24 | 56-79 | ADRNULL or MS individual address |

### 2f. Chan_Freq (type 5) — 7.2.19.6, Table 7.78

Always MBC header (LB=0) followed by BC_AP (section 2i).

| field | bits | offset | notes |
|---|---|---|---|
| Reserved | 14 | 21-34 | 0 |
| Reserved | 12 | 56-67 | 0 |
| CH_ADJ (channel being announced) | 12 | 68-79 | 1..4095 |

### 2g. Adjacent_Site (type 6) — 7.2.19.7, Table 7.79

Identical layout to Vote_Now: Parms1 = MS 14 bits of neighbour C_SYScode (21-34); Parms2 = ActConn-info-available 1 (56), Active_Connection 1 (57), Confirmed channel priority 3 (58-60), Adjacent channel priority 3 (61-63), Reserved 4 = 0000 (64-67), CH_ADJ 12 (68-79, 1..4095).

### 2h. Gen_Site_Params (type 7) — 7.2.19.8, Table 7.80 (bonus)

Parms1 Reserved 14 (21-34); Parms2: Current (Confirmed) Site Information 8 (56-63: Reserved 1, Hibernating_Flag 1 @57, Reserved 6 — 7.2.40 T7.101), Reserved 8 (64-71), Network Information 8 (72-79: Reg-and-TG-Subscription flag 1 @72, Reserved 7 — 7.2.41 T7.102).

### 2i. BC_AP appended MBC block — 7.1.1.1.5.1, Table 7.21

| field | bits | offset | notes |
|---|---|---|---|
| LB | 1 | 0 | 1 |
| PF | 1 | 1 | |
| CSBKO | 6 | 2-7 | = header CSBKO (40) |
| Reserved | 8 | 8-15 | 0000 0000 (note: no Colour Code here, unlike CG_AP) |
| Cdeftype | 4 | 16-19 | 0000 = CdefParms as below; others reserved |
| Reserved | 2 | 20-21 | 00 |
| CdefParms | 58 | 22-79 | see section 9 |

---------------------------------------------------------------------

## 3. Channel grants — [361-4] 7.1.1.1.1.x

Common layout (offsets):

| field | bits | offset | notes |
|---|---|---|---|
| LB | 1 | 0 | 1 CSBK / 0 MBC header |
| PF | 1 | 1 | |
| CSBKO | 6 | 2-7 | per PDU |
| FID | 8 | 8-15 | 0x00 |
| Logical Physical Channel Number | 12 | 16-27 | 0 invalid; 1..0xFFE logical channel; 0xFFF → MBC, absolute freq in CG_AP continuation |
| Logical Channel Number (slot) | 1 | 28 | 0 = TDMA channel 1; 1 = TDMA channel 2 |
| bit A (per PDU) | 1 | 29 | see table |
| Emergency | 1 | 30 | 0 non-emergency; 1 emergency |
| bit C (per PDU) | 1 | 31 | see table |
| Target / Destination Address | 24 | 32-55 | |
| Source Address | 24 | 56-79 | |

| PDU | Table | CSBKO | bit 29 | bit 31 | target |
|---|---|---|---|---|---|
| PV_GRANT | 7.9 | 11 0000₂ = 48 (0x30) | Reserved (0) | Offset (0 aligned, 1 offset timing) | called individual MS or gateway |
| TV_GRANT | 7.11 | 11 0001₂ = 49 (0x31) | Late_Entry (0 = part of call set-up, 1 = sent following set-up) | Offset | talkgroup |
| BTV_GRANT | 7.12 | 11 0010₂ = 50 (0x32) | Late Entry | Offset | talkgroup / ALLMSID(L/Z) |
| PD_GRANT (single item) | 7.13 | 11 0011₂ = 51 (0x33) | HI_RATE (0 single slot, 1 dual slot data) | Offset | individual / gateway |
| PD_GRANT multi-item (PD_GRANT_MI) | 7.13 | 11 0111₂ = 55 (0x37) | HI_RATE | Offset | |
| TD_GRANT (single item) | 7.15 | 11 0100₂ = 52 (0x34) | HI_RATE | Offset | talkgroup |
| TD_GRANT multi-item (TD_GRANT_MI) | 7.15 | 11 1000₂ = 56 (0x38) | HI_RATE | Offset | talkgroup |
| PV_GRANT_DX | 7.10 | 11 0101₂ = 53 (0x35) | Reserved (0) | Call Direction (0 = Target is called MS, 1 = Target is calling MS) | always offset timing |
| PD_GRANT_DX | 7.14 | 11 0110₂ = 54 (0x36) | HI_RATE = 0 always | Call Direction | always offset timing |

P_GRANT on payload channel (7.1.1.3.1, Table 7.29): same layout; CSBKO copied from TSCC grant; bits 29-31 shown as a merged 3-bit "HI_RATE / Emergency / Offset" field copied from the TSCC grant. Confident for all grants.

### 3a. CG_AP appended MBC block — 7.1.1.1.2, Table 7.16

| field | bits | offset | notes |
|---|---|---|---|
| LB | 1 | 0 | 1 |
| PF | 1 | 1 | |
| CSBKO | 6 | 2-7 | = CSBKO of the MBC header |
| Reserved | 4 | 8-11 | 0000 |
| Colour Code | 4 | 12-15 | CC of destination physical channel |
| Cdeftype | 4 | 16-19 | 0000 |
| Reserved | 2 | 20-21 | 00 |
| CdefParms | 58 | 22-79 | section 9 |

MV_AP (C_MOVE continuation, Table 7.18) and VN_AP (Vote_Now, Table 7.72) are byte-identical in layout to CG_AP.

---------------------------------------------------------------------

## 4. Payload-channel and move PDUs

### 4a. C_MOVE — 7.1.1.1.3.0, Table 7.17. CSBKO = 11 1001₂ = 57 (0x39)

| field | bits | offset | notes |
|---|---|---|---|
| LB | 1 | 0 | 1 CSBK / 0 MBC header (table labels it "Last First block (LB)" — typo) |
| PF | 1 | 1 | |
| CSBKO | 6 | 2-7 | 57 |
| FID | 8 | 8-15 | 0x00 |
| Reserved | 9 | 16-24 | 0 |
| Mask | 5 | 25-29 | |
| Reserved | 5 | 30-34 | 0 |
| Reg | 1 | 35 | |
| Backoff | 4 | 36-39 | |
| Reserved | 4 | 40-43 | 0000 |
| Physical Channel Number | 12 | 44-55 | new TSCC; 0xFFF → MV_AP continuation |
| MS address | 24 | 56-79 | MS individual address |

### 4b. P_CLEAR — 7.1.1.3.2, Table 7.30. CSBKO = 10 1110₂ = 46 (0x2E)

| field | bits | offset | notes |
|---|---|---|---|
| LB/PF/CSBKO/FID | 16 | 0-15 | LB=1 (CSBK); text also allows MBC form |
| Logical Physical Channel Number | 12 | 16-27 | 0 = return to last confirmed TSCC; 1..0xFFE LPCN; 0xFFF → MBC + continuation |
| Reserved | 1 | 28 | 0 |
| Reserved | 2 | 29-30 | 00 |
| G/I | 1 | 31 | 0 target is MS ID, 1 talkgroup; ALLMSI → G/I = 0 |
| Target Address | 24 | 32-55 | MS, TG or ALLMSI |
| Source Address | 24 | 56-79 | TSI |

### 4c. P_PROTECT — 7.1.1.3.3, Table 7.31. CSBKO = 10 1111₂ = 47 (0x2F)

| field | bits | offset | notes |
|---|---|---|---|
| LB/PF/CSBKO/FID | 16 | 0-15 | LB=1 |
| Reserved | 12 | 16-27 | 0 |
| Protect_Kind | 3 | 28-30 | 000 DIS_PTT; 001 EN_PTT; 010 ILLEGALLY_PARKED; 011 EN_PTT_ONE_MS; 1xx reserved (7.2.21 T7.82) |
| G/I | 1 | 31 | |
| Target Address | 24 | 32-55 | |
| Source Address | 24 | 56-79 | |

### 4d. P_MAINT — 7.1.1.4.3, Table 7.32. CSBKO = 10 1010₂ = 42 (0x2A). Sent by MS.

| field | bits | offset | notes |
|---|---|---|---|
| LB/PF/CSBKO/FID | 16 | 0-15 | LB=1 |
| Reserved | 12 | 16-27 | 0 |
| Maint_Kind | 3 | 28-30 | 000 DISCON; others reserved (7.2.22 T7.83) |
| Reserved | 1 | 31 | 0 |
| Target Address | 24 | 32-55 | TSI |
| Source Address | 24 | 56-79 | MS address |

---------------------------------------------------------------------

## 5. C_AHOY, C_ACKD, C_RAND

### 5a. C_AHOY (and P_AHOY) — 7.1.1.1.6, Table 7.22. CSBKO = 01 1100₂ = 28 (0x1C)

| field | bits | offset | notes |
|---|---|---|---|
| LB/PF/CSBKO/FID | 16 | 0-15 | LB=1, FID 0 |
| Service_Options_Mirror | 7 | 16-22 | for status service: 5 MSBs of status value |
| Service_Kind_Flag | 1 | 23 | meaning depends on Service_Kind |
| Ambient Listening Service | 1 | 24 | 1 = calling party requested ALS |
| G/I | 1 | 25 | 0 target individual, 1 talkgroup |
| Appended_Blocks (UAB) | 2 | 26-27 | number of UDT blocks MS must send; for status service: 2 LSBs of status |
| Service_Kind | 4 | 28-31 | |
| Target address | 24 | 32-55 | called MS or TG |
| Source Address / Gateway | 24 | 56-79 | calling party, gateway, auth challenge, or TSI |

### 5b. C_ACKD (TS acknowledgement) — 7.1.1.1.7, Table 7.23. CSBKO = 10 0000₂ = 32 (0x20)

| field | bits | offset | notes |
|---|---|---|---|
| LB/PF/CSBKO/FID | 16 | 0-15 | LB=1 |
| Response_Info | 7 | 16-22 | see below |
| Reason Code | 8 | 23-30 | `t t d a a a a a`: tt 00 NACK, 01 ACK, 10 QACK, 11 WACK; d 1 = TS→MS, 0 = MS→TS (or TS mirroring); aaaaa reason (7.2.8.0) |
| Reserved | 1 | 31 | 0 |
| Target address | 24 | 32-55 | individual address of MS originating the request |
| Additional Information (Source Address) | 24 | 56-79 | request's destination or gateway |

Response_Info (7.2.7 Table 7.41): Reason = Reg_Accepted (0110 0010₂ = 0x62) → 7-bit PowerSave_Offset; Reason = Accepted for Status Polling (0110 0011₂) → 7-bit status; Reason = TG Subscription/Attachment (0110 0101₂) → 7-bit index pattern; ALL OTHER reasons → G/I 1 bit (offset 16) + Response_Check 6 bits (17-22) = six LSBs of the NET+SITE part, i.e. bits 8..3 of the 16-bit C_SYScode numbered 16..1 (= (C_SYScode >> 2) & 0x3F).

Other ACK opcodes (B.1): C_ACKU 33 (0x21), P_ACKD 34 (0x22), P_ACKU 35 (0x23); same structure (7.1.1.3.5, 7.1.1.4.2).

### 5c. C_RAND — 7.1.1.2.1, Table 7.25. CSBKO = 01 1111₂ = 31 (0x1F)

| field | bits | offset | notes |
|---|---|---|---|
| LB/PF/CSBKO/FID | 16 | 0-15 | LB=1; FID labelled "Manufacturers Feature ID", 0x00 |
| Service_Options | 7 | 16-22 | service-specific (7.2.13); e.g. voice (T6.40): EMERG@16, Privacy@17, SUPED_SV@18, BCAST_SV@19, Reserved@20, PRIORTY_SV@21-22 |
| Proxy Flag | 1 | 23 | 0 = 1..20 extended BCD gateway digits, 1 = 21..44 |
| (unnamed, service-specific) | 4 | 24-27 | name cell is EMPTY in the PDF (verified with pdftotext -raw); remark "Contents dependant on the service being supported" |
| Service_Kind | 4 | 28-31 | e.g. 0000 IND_V_SRV, 0001 GRP_V_SRV, 0100 IND_SD_SRV (UDT short data), 1110 REG_SRV |
| Target_address or Gateway | 24 | 32-55 | |
| Source_address | 24 | 56-79 | requesting MS |

The 4 service-specific bits as given by clause 6 tables:
- Voice call (Table 6.40): Appended_Supplementary_Data (SUPED_VAL) 2 @24-25, ALS_SERV 1 @26, Reserved 1 @27.
- UDT short data (Table 6.55): Appended_Supplementary_Data 2 @24-25, Appended_UDT Short Data (SDATA_VAL) 2 @26-27.
- Registration (Table 6.9): Target Address Contents (TRGT_ADR_CNTS) 2 @24-25 (00 = 0x00 + C_SYScode, 01 = TG ID, 10 = TATTSI, 11 reserved), Appended UDT Short Data 2 @26-27. Registration Service_Options (16-22): Reserved, Privacy, IP_INFORM, PS_RQ(3), REG_DEREG — extraction order of rows reads Reserved@16, Privacy@17, IP_INFORM@18, PS_RQ@19-21, REG_DEREG@22 (medium confidence: row order inferred from table order).

---------------------------------------------------------------------

## 6. Short LC C_SYS_Parms / P_SYS_Parms and C_SYScode partition

Short LC = 28 bits ([361-1] 7.1 Fig 7.2: SLCO in bits 3..0 of octet 0, data in octets 1-3). Offsets below are within the 28-bit field, 0 = MSB (= x²⁷ term of the CRC-8 message, [361-1] B.3.7).

### 6a. C_SYS_Parms — [361-4] 7.1.2.1, Table 7.33. SLCO = 0010₂ = 2

| field | bits | offset (of 28) | notes |
|---|---|---|---|
| SLCO | 4 | 0-3 | 0010 |
| MODEL | 2 | 4-5 | 00 Tiny, 01 Small, 10 Large, 11 Huge |
| NET + SITE | 12 | 6-17 | partitioned per MODEL (below) |
| Reg | 1 | 18 | 1 = MS must register |
| Common_Slot_Counter | 9 | 19-27 | 0..511, +1 per C_SYS_Parms (every 120 ms), wraps 511→0 (5.1.3) |

MODEL+NET+SITE (14 bits) = the 14 MSBs of C_SYScode (PAR, the 2 LSBs, is not carried in the CACH — 5.1.1).

### 6b. P_SYS_Parms — 7.1.2.2, Table 7.34. SLCO = 0011₂ = 3

Same as C_SYS_Parms except bit 18 = Payload Channel Type (0 normal payload channel, 1 payload channel is composite control channel).

### 6c. C_SYScode (16 bits) — [361-4] 6.3.2.2.1.1 Table 6.5, Figure 6.15; PAR 6.3.2.2.1.4

Figure 6.15 numbers the bits 16 (MSB) .. 1 (LSB). Widths derived from Table 6.5 counts (512/8, 128/32, 16/256, 4/1024 → log2) and match Figure 6.15 column positions:

| MODEL | MODEL bits (16-15) | NET width / bits | SITE width / bits | PAR (2-1) | #nets / #sites | DMRLA |
|---|---|---|---|---|---|---|
| Tiny 00 | 2 | 9 (bits 14-6) | 3 (bits 5-3) | 2 | 512 / 8 | 1-3 |
| Small 01 | 2 | 7 (14-8) | 5 (7-3) | 2 | 128 / 32 | 1-5 |
| Large 10 | 2 | 4 (14-11) | 8 (10-3) | 2 | 16 / 256 | 1-8 |
| Huge 11 | 2 | 2 (14-13) | 10 (12-3) | 2 | 4 / 1024 | 1-10 |

PAR: 00 reserved; 01 Category A MSs only; 10 Category B only; 11 A and B.
Registration record (6.4.x Fig 6.19): SYS_AREA = the DMRLA most significant bits of SITE.
Note: Table 6.5 lists the SITE counts as values, presumably 0-based field values; text does not say whether SITE value 0 is valid (some descriptions display "site+1" — not in this text).

---------------------------------------------------------------------

## 7. Opcodes — [361-4] Annex B.1 Table B.1 (and B.2)

FID for all of these: 0000 0000₂ = 0x00.

| Alias | CSBKO bin | dec | hex |
|---|---|---|---|
| C_ALOHA | 01 1001 | 25 | 0x19 |
| C_UDTHD | 01 1010 | 26 | 0x1A |
| C_UDTHU | 01 1011 | 27 | 0x1B |
| C_AHOY / P_AHOY | 01 1100 | 28 | 0x1C |
| C_ACKVIT | 01 1110 | 30 | 0x1E |
| C_RAND (and P_RAND) | 01 1111 | 31 | 0x1F |
| C_ACKD | 10 0000 | 32 | 0x20 |
| C_ACKU | 10 0001 | 33 | 0x21 |
| P_ACKD | 10 0010 | 34 | 0x22 |
| P_ACKU | 10 0011 | 35 | 0x23 |
| C_DGNAHD | 10 0100 | 36 | 0x24 |
| C_DGNAHU | 10 0101 | 37 | 0x25 |
| C_BCAST | 10 1000 | 40 | 0x28 |
| P_MAINT | 10 1010 | 42 | 0x2A |
| P_CLEAR | 10 1110 | 46 | 0x2E |
| P_PROTECT | 10 1111 | 47 | 0x2F |
| PV_GRANT | 11 0000 | 48 | 0x30 |
| TV_GRANT | 11 0001 | 49 | 0x31 |
| BTV_GRANT | 11 0010 | 50 | 0x32 |
| PD_GRANT | 11 0011 | 51 | 0x33 |
| TD_GRANT | 11 0100 | 52 | 0x34 |
| PV_GRANT_DX | 11 0101 | 53 | 0x35 |
| PD_GRANT_DX | 11 0110 | 54 | 0x36 |
| PD_GRANT_MI | 11 0111 | 55 | 0x37 |
| TD_GRANT_MI | 11 1000 | 56 | 0x38 |
| C_MOVE | 11 1001 | 57 | 0x39 |

Anomaly: Table B.1 also lists BS_Dwn_Act (BS Outbound Activation, TS 102 361-2) as 56 / 11 1000₂ — the same value as TD_GRANT_MI. Present in the source as printed.

SLCO (Table B.2): 0 Null, 1 Activity Update, 2 C_SYS_Parms ("SYS_Parm"), 3 P_SYS_Parms, 4-11 reserved, 12-15 manufacturer.
Data Type (Slot Type) values ([361-1] 9.3.6 Table 9.22): 0011 CSBK, 0100 MBC Header, 0101 MBC Continuation, 0110 Data Header, 0111 Rate ½ Data, 1011 USBD ([361-4] Table 7.1 lists the same per PDU).

---------------------------------------------------------------------

## 8. CRC — [361-1] B.3.8, B.3.12, 7.2.1, 7.4

B.3.8 CRC-CCITT calculation (quoted): "Consider the n data bits as the coefficients of a polynomial M(x) of degree n-1, associating the MSB of the zero-th octet with x^(n-1) and the LSB of the last octet with x^0. Define the generator polynomial, GH(x), and the inversion polynomial, IH(x).
GH(x) = x^16 + x^12 + x^5 + 1 (B.18)
IH(x) = x^15 + x^14 + x^13 + ... + x^2 + x + 1 (B.19)
The CRC polynomial, FH(x), is then computed from the formula:
FH(x) = (x^16 M(x) mod GH(x)) + IH(x) (B.20)
modulo 2, i.e. in GF(2).
The coefficients of FH(x) are placed in the CRC field with the MSB of the zero-th octet of the CRC corresponding to x^15 and the LSB of the next octet of the CRC corresponding to x^0. For the CRC-CCITT calculation the initial remainder shall be 0000₁₆."

Interpretation: poly 0x1021, init 0x0000, MSB-first (non-reflected input and output), final XOR 0xFFFF (IH(x) = all 16 ones, i.e. the CRC IS inverted), stored big-endian in octets 10-11. Computed over the 10 octets (n = 80) of the CSBK ([361-1] 7.2.1: "96 bit CSBK (80 bits of signalling + 16 bits of CRC)").

B.3.12 Data Type CRC Mask: XORed onto the (already inverted) CRC after calculation and before FEC; receiver XORs after FEC decode before check. "A Data Type CRC Mask is not applied to CRCs residing in a Last Block (i.e. Data Continuation Last Block and MBC Continuation Last Block)". Table B.21:

| Data Type | mask | effective final XOR (0xFFFF ^ mask) |
|---|---|---|
| PI Header | 0x6969 | 0x9696 |
| Voice LC Header (24-bit RS) | 0x969696 | n/a |
| Terminator with LC (24-bit RS) | 0x999999 | n/a |
| CSBK | 0xA5A5 | 0x5A5A |
| MBC Header | 0xAAAA | 0x5555 |
| MBC Continuation | none ("None required for intermediate or last blocks") | 0xFFFF |
| Data Header (incl. UDT header) | 0xCCCC | 0x3333 |
| Unified Single Block Data | 0x3333 | 0xCCCC |
| Rate ½ / ¾ / 1 Data Continuation | 0x0F0 / 0x1FF / 0x10F (9-bit, only for CRC-9) | — |
| Reverse Channel (7-bit CRC) | 0x7A | — |

MBC ([361-1] 7.4.0): "The 16 bit CRC in the header shall include the data carried by the header. The 16 bit CRC in the last block shall be performed on all MBC blocks except the header block." So for a 2-block grant (header + CG_AP), the last-block CRC covers only the 10 octets of the CG_AP block (80 bits), with no mask. For >2 blocks, the text does not spell out whether the n bits are the 96 bits of each intermediate block plus the 80 bits of the last (intermediate blocks carry 95 data bits + LB per Fig 7.12) — ambiguous for 3/4-block MBCs.

UDT ([361-1] 9.2.13 Table 9.17D, 9.2.14 Table 9.17E, 8.2.2.5): UDT header = Data Header data type, Header CRC = CRC-CCITT B.3.8 over 10 octets, mask 0xCCCC. UDT last data block (Rate ½ Data type): 80 bits user data + 16-bit "Message CRC" per B.3.8, no mask (last block). Text does not explicitly state whether the message CRC spans all appended UDT blocks or only the last — "Message CRC ... for the data message" suggests all appended data blocks (ambiguous).

Short LC: CRC-8, G8(x) = x^8 + x^2 + x + 1 (0x07), init 0, no inversion, over the 28 bits (bit 3 of octet 0 = x^27 ... bit 0 of octet 3 = x^0), MSB of CRC = x^7 (B.3.7). No mask.

---------------------------------------------------------------------

## 9. Channel plan — [361-4] Annex C (informative) and CdefParms 7.2.42

### 9a. Fixed channel plan (C.1.1.2)

- fMS_Tx = fbase + ((CHAN − 1) × (fseparation / 1000)) MHz
- fMS_Rx = fMS_Tx ± fduplexsplit MHz; fduplexsplit defined as "MS Tx minus MS Rx"; sign from TXRX_SPLIT (Table C.2): 0 = MS Tx is high of MS Rx (→ Rx = Tx − split), 1 = MS Tx is low of MS Rx (→ Rx = Tx + split).
- fduplexsplit = 0..50 MHz in 2.5 kHz steps.
- CHAN = 1..4094 (12-bit, Table C.5); fbase is the frequency of CHAN = 1.

Table C.1 SEP (4 bits): 0000 5 kHz; 0001 6.25; 0010 10; 0011 12.5; 0100 15; 0101 20; 0110 25; 0111 30; 1xxx reserved.
Table C.3 DUPLEX_SPLIT: code × 2.5 kHz; example codes printed as 15-bit groups (`000 0111 0011 0000` = 1840 → 4600 kHz; 3200 → 8 MHz; 4000 → 10 MHz; `100 0110 0101 0000` = 18000 → 45 MHz). Width appears to be 15 bits (inferred from digit grouping; 50 MHz/2.5 kHz = 20000 needs 15 bits).
Table C.4 BAND (7 bits printed): fbase = code × 10 MHz (examples 3→30, 4→40, 5→50, 6→60, 7→70, 45→450, 80→800, 100→1000 MHz). The "×10" is inferred from all listed examples; text only lists the examples.
These are physical-layer configuration parameters, not over-the-air PDU fields (C.1.1.1).

### 9b. CdefParms (Cdeftype = 0000) — 7.2.42 Table 7.103, C.1.1.4 Table C.7

Offsets within the appended block (CG_AP / MV_AP / VN_AP / BC_AP):

| field | bits | offset | notes |
|---|---|---|---|
| CHAN (logical physical channel number) | 12 | 22-33 | |
| TXMHz | 10 | 34-43 | integer MHz (e.g. 50 = 00 0011 0010, 999 = 11 1110 0111) |
| TXKHz | 13 | 44-56 | fractional part in 125 Hz steps, 0..7999 (1 1111 0011 1111 = +999 875 Hz) |
| RXMHz | 10 | 57-66 | integer MHz |
| RXKHz | 13 | 67-79 | 125 Hz steps |

Absolute Tx (MHz) = TXMHz + TXKHz × 125 / 1 000 000; Rx likewise. C.1.1.4 says these are the MS transmitter and receiver frequencies. Cdeftype 0001-1111: 58 bits reserved.
