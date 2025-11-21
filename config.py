import os
from dotenv import load_dotenv
import pydantic
from typing import Optional
from pydantic import BaseModel, Field
import json
import base64
from datetime import datetime, timezone, timedelta
import uuid
import secrets
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_pem_public_key
import base64
import binascii
import hashlib

load_dotenv()

AUTH_URL = "https://testmpi.3dsecure.az/cgi-bin/cgi_link"
TEST_MODE = True

TERMINAL_ID = os.getenv("TEST_TERMINAL") or "null"

AZERICARD_API_PRIVATE_KEY = os.getenv("AZERICARD_API_PRIVATE_KEY") or "null"
AZERICARD_API_PUBLIC_KEY = os.getenv("AZERICARD_API_PUBLIC_KEY") or "null"


class AuthConfig(BaseModel):
    private_key_path: str
    public_key_path: str
    mpi_public_key_path: str = ""

auth_config = AuthConfig(
    private_key_path=os.getenv("PRIVATE_KEY_PATH") or "",
    public_key_path=os.getenv("PUBLIC_KEY_PATH") or "",
    mpi_public_key_path=os.getenv("MPI_PUBLIC_KEY_PATH") or "",
)
# PAN	4127208106517948
# EXP_MONTH	06
# EXP_YEAR	30
# CVV	671
# SMS OTP	1111
    
class CardInfo(BaseModel):
    PAN: str
    EXP_MONTH: str
    EXP_YEAR: str
    CVV: str
    SMS_OTP: str

    def to_dict(self):
        return {
            "PAN": self.PAN,
            "EXP_MONTH": self.EXP_MONTH,
            "EXP_YEAR": self.EXP_YEAR,
            "CVV": self.CVV,
            "SMS_OTP": self.SMS_OTP
        }
    
    def default_values(self):
        return {
            "PAN": "4127208106517948",
            "EXP_MONTH": "06",
            "EXP_YEAR": "30",
            "CVV": "671",
            "SMS_OTP": "1111"
        }

# Example of M_INFO encoded in base64
#    "M_INFO"="ewoiYnJvd3NlclNjcmVlbkhlaWdodCI6IjE5MjAiLAoiY
# nJvd3NlclNjcmVlbldpZHRoIjoiMTA4MCIs
# CiJicm93c2VyVFoiOiIwIiw
# KIm1vYmlsZVBob25lIiA6ey AiY2MiOiI5OTQiLCAic3Vic2NyaWJlciI6IjU1Nzc3Nzc3Nzc3IiB9
# Cn0=",
#    "mobilePhone": {
#        "cc": "994",
#        "subscriber": "5077777777"
#    }

def default_m_info():
    return f"""{{
"browserScreenHeight": "1920",
"browserScreenWidth": "1080",
"browserTZ": "0",
"mobilePhone": {{"cc": "994", "subscriber": "5077777777"}}
    }}"""

def encode_m_info(m_info: str):
    return base64.b64encode(m_info.encode()).decode("utf-8")

class M_INFO(BaseModel):
    browserScreenHeight: int
    browserScreenWidth: int
    browserTZ: int
    mobilePhone: dict

    def to_dict(self):
        return {
            "browserScreenHeight": self.browserScreenHeight,
            "browserScreenWidth": self.browserScreenWidth,
            "browserTZ": self.browserTZ,
            "mobilePhone": self.mobilePhone
        }
    
    def default_values(self):
        return f"""{{
        "browserScreenHeight": "1920",
        "browserScreenWidth": "1080",
        "browserTZ": "0",
        "mobilePhone": {{"cc": "994", "subscriber": "5077777777"}}
        }}"""

class PaymentConfig(BaseModel):
    private_key_path: str = auth_config.private_key_path
    public_key_path: str = auth_config.public_key_path
    amount: str = "11.48"
    currency: str = "AZN"
    order_id: str = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")#"9"
    desc: str = "Test"
    merchant_name: str = "bakvista.com"
    merchant_url: str = "http://162.55.61.229"
    terminal: str = TERMINAL_ID
    email: str = "info@bakvista.az"
    trtype: str = "1" # That is the type of operation, 1 - Authorization and checkout, 0 - Authorization  block amount	
    country: str = "AZ"
    merch_gmt: str = "+4"
    backref: str = "http://162.55.61.229:8000/api/callback" 
    timestamp: str = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")#.astimezone(timezone(timedelta(hours=4))).strftime("%Y%m%d%H%M%S")
    nonce: str = secrets.token_hex(8)  # 16 hex chars (8 bytes) - matches working PHP implementation
    lang: str = "en"  # CRITICAL: lowercase 'az' is language code (ISO 639-1), 'AZ' is country code!
    MAC: str = ""
    P_SIGN: str = ""
    name: str = "Test Testov"
    m_info: str = "ewoiYnJvd3NlclNjcmVlbkhlaWdodCI6IjE5MjAiLAoiYnJvd3NlclNjcmVlbldpZHRoIjoiMTA4MCIsCiJicm93c2VyVFoiOiIwIiwKIm1vYmlsZVBob25lIiA6eyAiY2MiOiI5OTQiLCAic3Vic2NyaWJlciI6IjU1Nzc3Nzc3Nzc3IiB9Cn0="#encode_m_info(default_m_info())

    def model_post_init(self, __context):
        # Build MAC and signature AFTER object is fully created
        self.MAC = self.build_mac_string()
        print(f"M_INFO: {self.m_info}")
        print(f"MAC: {self.MAC}")
        self.P_SIGN = self.sign()
        print(f"P_SIGN: {self.P_SIGN}")

    def read_private_key(self):
        with open(auth_config.private_key_path, "rb") as key_file:
            private_key = load_pem_private_key(key_file.read(), password=None)
        return private_key

    def read_public_key(self):
        with open(auth_config.public_key_path, "rb") as key_file:
            public_key = load_pem_public_key(key_file.read())
        return public_key

    def sign(self):
        mac = self.build_mac_string()
        private_key = self.read_private_key()

        signature = private_key.sign(
            mac.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256()
        )

        p_sign_hex = binascii.hexlify(signature).decode("utf-8").lower()
        self.P_SIGN = p_sign_hex
        return p_sign_hex

    def verify(self):
        public_key = self.read_public_key()
        signature = bytes.fromhex(p_sign_hex)
        mac = self.build_mac_string()
        try:
            public_key.verify(
                signature,
                mac.encode("utf-8"),
                padding.PKCS1v15(),
                hashes.SHA256()
            )
            return True
        except Exception:
            return False
    
    def build_mac_string(self):
        # CRITICAL: Use byte length (encode to UTF-8 then get length) as per Azericard PHP implementation
        amount_bytes = len(self.amount.encode('utf-8'))
        currency_bytes = len(self.currency.encode('utf-8'))
        terminal_bytes = len(self.terminal.encode('utf-8'))
        trtype_bytes = len(self.trtype.encode('utf-8'))
        timestamp_bytes = len(self.timestamp.encode('utf-8'))
        nonce_bytes = len(self.nonce.encode('utf-8'))
        merchant_url_bytes = len(self.merchant_url.encode('utf-8'))
        
        if self.trtype == "1" or self.trtype == "0":
            to_sign = f"{amount_bytes}{self.amount}{currency_bytes}{self.currency}{terminal_bytes}{self.terminal}{trtype_bytes}{self.trtype}{timestamp_bytes}{self.timestamp}{nonce_bytes}{self.nonce}{merchant_url_bytes}{self.merchant_url}"
            print(f"To sign: {to_sign}")
            self.MAC = to_sign
            #self.P_SIGN = hashlib.sha256(to_sign.encode("utf-8")).hexdigest()
        elif self.trtype == "21":
            to_sign = f"{amount_bytes}{self.amount}{terminal_bytes}{self.terminal}{approval_bytes}{self.approval}{rrn_bytes}{self.rrn}{int_ref_bytes}{self.int_ref}"
            print(f"To sign: {to_sign}")
            self.MAC = to_sign
            #self.P_SIGN = hashlib.sha256(to_sign.encode("utf-8")).hexdigest()
        else:
            raise ValueError(f"Invalid trtype: {self.trtype}")
        
        return self.MAC

    def print_payment_config(self):
        # need to print the payment config in a pretty format
        print(json.dumps(self.to_dict(), indent=4))
        
    def print_terminal(self):
        print(self.terminal)
    
    def print_to_sign(self):
        print(self.calculate_to_sign())

    def print_m_info(self):
        print(f"M_INFO: {self.m_info}")
        print(f"M_INFO Base64: {encode_m_info(self.m_info)}")

    def to_dict(self):
        return {
            "amount": self.amount,
            "currency": self.currency,
            "order_id": self.order_id,
            "desc": self.desc,
            "merchant_name": self.merchant_name,
            "merchant_url": self.merchant_url,
            "terminal": self.terminal,
            "email": self.email,
            "trtype": self.trtype,
            "country": self.country,
            "merch_gmt": self.merch_gmt,
            "backref": self.backref,
            "timestamp": self.timestamp,
            "nonce": self.nonce,
            "lang": self.lang,
            "P_SIGN": self.P_SIGN,
            "name": self.name,
            "M_INFO": self.m_info, #encode_m_info(self.m_info),
        }


payment_config = PaymentConfig()
