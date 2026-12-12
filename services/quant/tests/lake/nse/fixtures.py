"""Made-up bhavcopy files with NSE's real headers (checked 2026-12-11) and invented rows.

Real NSE files never go into git (rule 9). Symbols and ISINs below do not exist.
"""

import io
import zipfile

FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)

CM_2006_HEADER = "SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TOTTRDVAL,TIMESTAMP,"
CM_HEADER = "SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TOTTRDVAL,TIMESTAMP,TOTALTRADES,ISIN,"
UDIFF_HEADER = (
    "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,StrkPric,"
    "OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,"
    "ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4"
)

CM_2006_ROWS = [
    "ALPHATEST,EQ,100,110,95.5,105.25,105,99.75,1000,104500.5,2-JAN-2006,",
    "BETATEST,BE,20,21,19,20.5,20.4,20,300,6150,2-JAN-2006,",
]
CM_ROWS = [
    "ALPHATEST,EQ,100,110,95.5,105.25,105,99.75,1000,104500.5,09-MAR-2015,42,INE000Z01011,",
    "BONDTEST,N3,990,990,990,990,990,980,50,49500,09-MAR-2015,1,INE000Z07022,",
]
UDIFF_ROWS = [
    "2026-12-10,2026-12-10,CM,NSE,STK,90001,INE000Z01011,ALPHATEST,EQ,,,,,ALPHA TEST LTD,100.00,110.00,"
    "95.50,105.25,105.00,99.75,,105.25,,,1000,104500.50,42,F1,1,,,,,",
    "2026-12-10,2026-12-10,CM,NSE,STK,90002,IN0000Z00033,GOLDTEST,GB,,,,,2.5%GOLDTEST2028,12840.00,12843.00,"
    "12790.00,12811.39,12810.00,12808.33,,12811.39,,,138,1768277.96,38,F1,1,,,,,",
]


def zipped(*lines: str, member: str = "bhav.csv", compressed: bool = False) -> bytes:
    buffer = io.BytesIO()
    method = zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED
    with zipfile.ZipFile(buffer, "w", compression=method) as archive:
        # A fixed timestamp inside the zip, so the same lines always give the same bytes.
        info = zipfile.ZipInfo(member, date_time=FIXED_ZIP_TIME)
        info.compress_type = method
        archive.writestr(info, "\n".join(lines) + "\n")
    return buffer.getvalue()
