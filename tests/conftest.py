"""Values the settings require, so the tests run without a .env file.

Set before any test module imports ``app`` (pytest loads this file first). Real values
from the environment or .env win, because ``setdefault`` keeps them.
"""

import os

TEST_ENV = {
    "DB_PASSWORD": "test",
    "RABBITMQ_PASSWORD": "test",
    "RAHKARAN_BASE_URL": "https://rahkaran.test/",
    "RAHKARAN_MACHINE_NAME": "test",
    "RAHKARAN_STORE_ID": "4",
    "RAHKARAN_INVENTORY_ID": "4",
    "RAHKARAN_SALES_AREA_ID": "1",
    "RAHKARAN_SALES_AGENT_ID": "1",
    "RAHKARAN_DOCUMENT_PATTERN_ID": "1",
    "RAHKARAN_CURRENCY_ID": "1",
    "RAHKARAN_SETTLEMENT_POLICY_ID": "1",
    "RAHKARAN_THIRD_PARTY_SETTLEMENT_POLICY_ID": "1",
    "RAHKARAN_THIRD_PARTY_PAYMENT_TYPE": "1",
    "RAHKARAN_BANK_REF": "1",
    "RAHKARAN_BANK_ACCOUNT_REF": "1",
    "RAHKARAN_DEFAULT_CUSTOMER_ID": "1",
}
for key, value in TEST_ENV.items():
    os.environ.setdefault(key, value)
