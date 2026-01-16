import sqlalchemy
from sqlalchemy import Column, String, DateTime, Numeric, Text, Enum, ForeignKey, JSON
from sqlalchemy.orm import declarative_base, relationship, Session
from sqlalchemy.sql import func
import os
from dotenv import load_dotenv
from datetime import datetime
import enum

load_dotenv()

Base = declarative_base()


class PaymentStatus(enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ReversalType(enum.Enum):
    REFUND = "21"      # Credit back after settlement
    REVERSAL = "22"    # Void before settlement
    ADVICE = "24"      # Reversal advice


class ReversalStatus(enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


# Payment Request - stores initial payment data sent to Azericard
class Payment(Base):
    __tablename__ = "payments"
    
    id = Column(sqlalchemy.Integer, primary_key=True, autoincrement=True)
    order_id = Column(String(50), unique=True, nullable=False, index=True)
    
    # Payment details
    amount = Column(String(20), nullable=False)
    currency = Column(String(10), default="AZN")
    terminal = Column(String(20), nullable=False)
    trtype = Column(String(5), default="1")  # 1=auth+checkout, 0=auth only
    
    # Merchant info
    merchant_name = Column(String(255))
    merchant_url = Column(String(500))
    desc = Column(String(500))
    email = Column(String(255))
    name = Column(String(255))  # Customer name
    
    # Technical fields
    timestamp = Column(String(20))
    nonce = Column(String(50))
    p_sign = Column(Text)
    backref = Column(String(500))
    lang = Column(String(10), default="en")
    country = Column(String(10), default="AZ")
    merch_gmt = Column(String(10), default="+4")
    m_info = Column(Text)  # Base64 encoded browser info
    
    # Status tracking
    status = Column(sqlalchemy.Enum(PaymentStatus), default=PaymentStatus.PENDING)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    callback = relationship("PaymentCallback", back_populates="payment", uselist=False)
    reversals = relationship("PaymentReversal", back_populates="payment")


# Payment Callback - stores data received from Azericard after payment
class PaymentCallback(Base):
    __tablename__ = "payment_callbacks"
    
    id = Column(sqlalchemy.Integer, primary_key=True, autoincrement=True)
    order_id = Column(String(50), ForeignKey("payments.order_id"), nullable=False, index=True)
    
    # Callback fields from Azericard
    terminal = Column(String(20))
    trtype = Column(String(5))
    amount = Column(String(20))
    currency = Column(String(10))
    action = Column(String(10))      # 0=success, other=failure
    rc = Column(String(10))          # Response code
    approval = Column(String(20))    # Approval code (needed for refund)
    rrn = Column(String(50))         # Retrieval Reference Number (needed for refund)
    int_ref = Column(String(50))     # Internal Reference (needed for refund)
    
    # Additional callback fields
    timestamp = Column(String(20))
    nonce = Column(String(50))
    p_sign = Column(Text)
    email = Column(String(255))
    masked_card = Column(String(30))  # e.g., "412720***7948"
    lang = Column(String(10))
    
    # Signature verification
    signature_valid = Column(sqlalchemy.Boolean, default=False)
    
    # Timestamps
    received_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Raw callback data as JSON for debugging
    raw_data = Column(JSON)
    
    # Relationship
    payment = relationship("Payment", back_populates="callback")


# Payment Reversal - stores refund/reversal requests and responses
class PaymentReversal(Base):
    __tablename__ = "payment_reversals"
    
    id = Column(sqlalchemy.Integer, primary_key=True, autoincrement=True)
    order_id = Column(String(50), ForeignKey("payments.order_id"), nullable=False, index=True)
    
    # Reversal request data
    amount = Column(String(20), nullable=False)
    currency = Column(String(10), default="AZN")
    terminal = Column(String(20))
    trtype = Column(sqlalchemy.Enum(ReversalType), nullable=False)  # 21, 22, or 24
    rrn = Column(String(50))         # From original callback
    int_ref = Column(String(50))     # From original callback
    
    # Technical fields
    timestamp = Column(String(20))
    nonce = Column(String(50))
    p_sign = Column(Text)
    
    # Response from Azericard
    response_status = Column(sqlalchemy.Integer)  # HTTP status code
    response_body = Column(Text)                  # Raw response
    response_action = Column(String(10))          # 0=success
    response_rc = Column(String(10))              # Response code
    
    # Status tracking
    status = Column(sqlalchemy.Enum(ReversalStatus), default=ReversalStatus.PENDING)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    processed_at = Column(DateTime(timezone=True))
    
    # Relationship
    payment = relationship("Payment", back_populates="reversals")


def get_database_url():
    DB_HOST = os.getenv("PGHOST")
    DB_PORT = os.getenv("PGPORT")
    DB_NAME = os.getenv("PGDATABASE")
    DB_USER = os.getenv("PGUSER")
    DB_PASSWORD = os.getenv("PGPASSWORD")
    DB_SSLMODE = os.getenv("PGSSLMODE")
    DB_CHANNELBINDING = os.getenv("PGCHANNELBINDING")
    return f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}?sslmode=require&channel_binding=require"


def init_engine():
    DATABASE_URL = get_database_url()
    print(f"DATABASE_URL: {DATABASE_URL}")
    try:
        engine = sqlalchemy.create_engine(DATABASE_URL)
        print(f"connected to {DATABASE_URL}")
        return engine
    except Exception as e:
        print(f"Error connecting to the database: {e}")
        return None


def get_session():
    """Get a database session"""
    engine = init_engine()
    if engine:
        return Session(engine)
    return None


def create_tables():
    """Create all tables in the database"""
    engine = init_engine()
    if engine:
        try:
            Base.metadata.create_all(engine)
            print("All tables created successfully:")
            print("  - payments")
            print("  - payment_callbacks")
            print("  - payment_reversals")
        except Exception as e:
            print(f"Error creating tables: {e}")


def drop_tables():
    """Drop all tables (use with caution!)"""
    engine = init_engine()
    if engine:
        try:
            Base.metadata.drop_all(engine)
            print("All tables dropped successfully")
        except Exception as e:
            print(f"Error dropping tables: {e}")


# ============== CRUD Operations ==============

def save_payment(session: Session, payment_data: dict) -> Payment:
    """Save a new payment request"""
    payment = Payment(
        order_id=payment_data.get("order_id"),
        amount=payment_data.get("amount"),
        currency=payment_data.get("currency", "AZN"),
        terminal=payment_data.get("terminal"),
        trtype=payment_data.get("trtype", "1"),
        merchant_name=payment_data.get("merchant_name"),
        merchant_url=payment_data.get("merchant_url"),
        desc=payment_data.get("desc"),
        email=payment_data.get("email"),
        name=payment_data.get("name"),
        timestamp=payment_data.get("timestamp"),
        nonce=payment_data.get("nonce"),
        p_sign=payment_data.get("P_SIGN"),
        backref=payment_data.get("backref"),
        lang=payment_data.get("lang", "en"),
        country=payment_data.get("country", "AZ"),
        merch_gmt=payment_data.get("merch_gmt", "+4"),
        m_info=payment_data.get("M_INFO"),
        status=PaymentStatus.PENDING,
    )
    session.add(payment)
    session.commit()
    session.refresh(payment)
    return payment


def save_callback(session: Session, callback_data: dict, signature_valid: bool = False) -> PaymentCallback:
    """Save callback data received from Azericard"""
    callback = PaymentCallback(
        order_id=callback_data.get("ORDER"),
        terminal=callback_data.get("TERMINAL"),
        trtype=callback_data.get("TRTYPE"),
        amount=callback_data.get("AMOUNT"),
        currency=callback_data.get("CURRENCY"),
        action=callback_data.get("ACTION"),
        rc=callback_data.get("RC"),
        approval=callback_data.get("APPROVAL"),
        rrn=callback_data.get("RRN"),
        int_ref=callback_data.get("INT_REF"),
        timestamp=callback_data.get("TIMESTAMP"),
        nonce=callback_data.get("NONCE"),
        p_sign=callback_data.get("P_SIGN"),
        email=callback_data.get("EMAIL"),
        masked_card=callback_data.get("MASKED_CARD"),
        lang=callback_data.get("LANG"),
        signature_valid=signature_valid,
        raw_data=callback_data,
    )
    session.add(callback)
    
    # Update payment status based on callback
    payment = session.query(Payment).filter(Payment.order_id == callback_data.get("ORDER")).first()
    if payment:
        if callback_data.get("ACTION") == "0" and signature_valid:
            payment.status = PaymentStatus.SUCCESS
        else:
            payment.status = PaymentStatus.FAILED
    
    session.commit()
    session.refresh(callback)
    return callback


def save_reversal(session: Session, reversal_data: dict, response_data: dict = None) -> PaymentReversal:
    """Save a reversal request and response"""
    trtype_map = {"21": ReversalType.REFUND, "22": ReversalType.REVERSAL, "24": ReversalType.ADVICE}
    
    reversal = PaymentReversal(
        order_id=reversal_data.get("ORDER"),
        amount=reversal_data.get("AMOUNT"),
        currency=reversal_data.get("CURRENCY", "AZN"),
        terminal=reversal_data.get("TERMINAL"),
        trtype=trtype_map.get(reversal_data.get("TRTYPE"), ReversalType.REFUND),
        rrn=reversal_data.get("RRN"),
        int_ref=reversal_data.get("INT_REF"),
        timestamp=reversal_data.get("TIMESTAMP"),
        nonce=reversal_data.get("NONCE"),
        p_sign=reversal_data.get("P_SIGN"),
        status=ReversalStatus.PENDING,
    )
    
    if response_data:
        reversal.response_status = response_data.get("status_code")
        reversal.response_body = response_data.get("body")
        reversal.processed_at = datetime.utcnow()
        # Parse response to determine success/failure
        if response_data.get("status_code") == 200:
            reversal.status = ReversalStatus.SUCCESS
        else:
            reversal.status = ReversalStatus.FAILED
    
    session.add(reversal)
    session.commit()
    session.refresh(reversal)
    return reversal


def get_payment_by_order(session: Session, order_id: str) -> Payment:
    """Get payment by order_id"""
    return session.query(Payment).filter(Payment.order_id == order_id).first()


def get_callback_by_order(session: Session, order_id: str) -> PaymentCallback:
    """Get callback by order_id"""
    return session.query(PaymentCallback).filter(PaymentCallback.order_id == order_id).first()


def get_reversals_by_order(session: Session, order_id: str) -> list:
    """Get all reversals for an order"""
    return session.query(PaymentReversal).filter(PaymentReversal.order_id == order_id).all()


# ============== Pydantic Model Helpers ==============
# These functions work directly with Pydantic classes from config.py

def save_callback_from_pydantic(callback_obj, signature_valid: bool = False) -> PaymentCallback:
    """
    Save callback directly from config.PaymentCallback Pydantic object.
    
    Usage:
        from config import PaymentCallback
        callback = PaymentCallback(ORDER="123", AMOUNT="10", ...)
        save_callback_from_pydantic(callback, signature_valid=True)
    """
    session = get_session()
    if not session:
        print("[DB] ERROR: Could not get database session")
        return None
    
    try:
        callback_db = PaymentCallback(
            order_id=callback_obj.ORDER,
            terminal=callback_obj.TERMINAL,
            trtype=callback_obj.TRTYPE,
            amount=callback_obj.AMOUNT,
            currency=callback_obj.CURRENCY,
            action=callback_obj.ACTION,
            rc=callback_obj.RC,
            approval=callback_obj.APPROVAL,
            rrn=callback_obj.RRN,
            int_ref=callback_obj.INT_REF,
            timestamp=callback_obj.TIMESTAMP,
            nonce=callback_obj.NONCE,
            p_sign=callback_obj.P_SIGN,
            email=callback_obj.EMAIL,
            masked_card=callback_obj.MASKED_CARD,
            lang=callback_obj.LANG,
            signature_valid=signature_valid,
            raw_data=callback_obj.model_dump(),
        )
        session.add(callback_db)
        
        # Update payment status if exists
        payment = session.query(Payment).filter(Payment.order_id == callback_obj.ORDER).first()
        if payment:
            if callback_obj.ACTION == "0" and signature_valid:
                payment.status = PaymentStatus.SUCCESS
            else:
                payment.status = PaymentStatus.FAILED
        
        session.commit()
        session.refresh(callback_db)
        print(f"[DB] Saved callback for ORDER: {callback_obj.ORDER}")
        return callback_db
    except Exception as e:
        session.rollback()
        print(f"[DB] ERROR saving callback: {e}")
        return None
    finally:
        session.close()


def save_reversal_from_pydantic(reversal_obj, response_status: int = None, response_body: str = None) -> PaymentReversal:
    """
    Save reversal directly from config.PaymentReversal Pydantic object.
    
    Usage:
        from config import PaymentReversal
        reversal = PaymentReversal(ORDER="123", AMOUNT="10", TRTYPE="21", ...)
        save_reversal_from_pydantic(reversal, response_status=200, response_body="OK")
    """
    session = get_session()
    if not session:
        print("[DB] ERROR: Could not get database session")
        return None
    
    trtype_map = {"21": ReversalType.REFUND, "22": ReversalType.REVERSAL, "24": ReversalType.ADVICE}
    
    try:
        reversal_db = PaymentReversal(
            order_id=reversal_obj.ORDER,
            amount=reversal_obj.AMOUNT,
            currency=reversal_obj.CURRENCY,
            terminal=reversal_obj.TERMINAL,
            trtype=trtype_map.get(reversal_obj.TRTYPE, ReversalType.REFUND),
            rrn=reversal_obj.RRN,
            int_ref=reversal_obj.INT_REF,
            timestamp=reversal_obj.TIMESTAMP,
            nonce=reversal_obj.NONCE,
            p_sign=reversal_obj.P_SIGN,
            status=ReversalStatus.PENDING,
        )
        
        if response_status is not None:
            reversal_db.response_status = response_status
            reversal_db.response_body = response_body
            reversal_db.processed_at = datetime.utcnow()
            if response_status == 200:
                reversal_db.status = ReversalStatus.SUCCESS
            else:
                reversal_db.status = ReversalStatus.FAILED
        
        session.add(reversal_db)
        session.commit()
        session.refresh(reversal_db)
        print(f"[DB] Saved reversal for ORDER: {reversal_obj.ORDER}, TRTYPE: {reversal_obj.TRTYPE}")
        return reversal_db
    except Exception as e:
        session.rollback()
        print(f"[DB] ERROR saving reversal: {e}")
        return None
    finally:
        session.close()


def save_payment_from_pydantic(payment_obj) -> Payment:
    """
    Save payment directly from config.PaymentConfig Pydantic object.
    
    Usage:
        from config import PaymentConfig
        pc = PaymentConfig()
        save_payment_from_pydantic(pc)
    """
    session = get_session()
    if not session:
        print("[DB] ERROR: Could not get database session")
        return None
    
    try:
        payment_db = Payment(
            order_id=payment_obj.order_id,
            amount=payment_obj.amount,
            currency=payment_obj.currency,
            terminal=payment_obj.terminal,
            trtype=payment_obj.trtype,
            merchant_name=payment_obj.merchant_name,
            merchant_url=payment_obj.merchant_url,
            desc=payment_obj.desc,
            email=payment_obj.email,
            name=payment_obj.name,
            timestamp=payment_obj.timestamp,
            nonce=payment_obj.nonce,
            p_sign=payment_obj.P_SIGN,
            backref=payment_obj.backref,
            lang=payment_obj.lang,
            country=payment_obj.country,
            merch_gmt=payment_obj.merch_gmt,
            m_info=payment_obj.m_info,
            status=PaymentStatus.PENDING,
        )
        session.add(payment_db)
        session.commit()
        session.refresh(payment_db)
        print(f"[DB] Saved payment for ORDER: {payment_obj.order_id}")
        return payment_db
    except Exception as e:
        session.rollback()
        print(f"[DB] ERROR saving payment: {e}")
        return None
    finally:
        session.close()


def get_callback_as_dict(order_id: str) -> dict:
    """
    Get callback data as dict (compatible with config.PaymentCallback).
    Returns None if not found.
    """
    session = get_session()
    if not session:
        return None
    
    try:
        callback_db = session.query(PaymentCallback).filter(PaymentCallback.order_id == order_id).first()
        if callback_db:
            return {
                "ORDER": callback_db.order_id,
                "TERMINAL": callback_db.terminal,
                "TRTYPE": callback_db.trtype,
                "AMOUNT": callback_db.amount,
                "CURRENCY": callback_db.currency,
                "ACTION": callback_db.action,
                "RC": callback_db.rc,
                "APPROVAL": callback_db.approval,
                "RRN": callback_db.rrn,
                "INT_REF": callback_db.int_ref,
                "TIMESTAMP": callback_db.timestamp,
                "NONCE": callback_db.nonce,
                "P_SIGN": callback_db.p_sign,
                "EMAIL": callback_db.email,
                "MASKED_CARD": callback_db.masked_card,
                "LANG": callback_db.lang,
            }
        return None
    finally:
        session.close()


if __name__ == "__main__":
    engine = init_engine()
    create_tables()