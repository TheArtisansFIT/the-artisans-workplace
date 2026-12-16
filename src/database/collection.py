EXPENSE_DESCRIPTION_MAX = 255
EXPENSE_AMOUNT_MAX = 1_000_000_000

users_validator = {
    "bsonType": "object",
    "required": ["_id", "email", "display_name", "hashed_password", "created_at"],
    "properties": {
        "_id": {
            "bsonType": "string"
        },
        "email": {
            "bsonType": "string",
            "maxLength": 254,
            "pattern": "^[^@]+@[^@]+\\.[^@]+$"
        },
        "display_name": {
            "bsonType": "string",
            "minLength": 2,
            "maxLength": 100
        },
        "hashed_password": {
            "bsonType": "string",
            "maxLength": 255
        },
        "bank_name": {
            "bsonType": "string",
            "minLength": 1,
            "maxLength": 100
        },
        "account_number": {
            "bsonType": "string",
            "minLength": 4,
            "maxLength": 40
        },
        "account_holder": {
            "bsonType": "string",
            "minLength": 2,
            "maxLength": 100
        },
        "created_at": {
            "bsonType": "date"
        }
    }
}

groups_validator = {
    "bsonType": "object",
    "required": ["_id", "creator_id", "display_name", "max_member", "created_at"],
    "properties": {
        "_id": {
            "bsonType": "string"
        },
        "creator_id": {
            "bsonType": "string",
        },
        "display_name": {
            "bsonType": "string",
            "minLength": 2,
            "maxLength": 100
        },
        "description": {
            "bsonType": "string",
            "maxLength": 200
        },
        "max_member": {
            "bsonType": "int",
            "minimum": 2
        },
        "membership_revision": {
            "bsonType": ["int", "long"]
        },
        "created_at": {
            "bsonType": "date"
        }
    }
}

group_invitations_validator = {
    "bsonType": "object",
    "required": ["_id", "join_code", "group_id", "duration", "created_at"],
    "properties": {
        "_id": {
            "bsonType": "string"
        },
        "join_code": {
            "bsonType": "string",
            "maxLength": 15
        },
        "group_id": {
            "bsonType": "string"
        },
        "duration": {
            "bsonType": "int",
            "minimum": 1
        },
        "created_at": {
            "bsonType": "date"
        }
    }
}

group_memberships_validator = {
    "bsonType": "object",
    "required": ["_id", "group_id", "user_id", "role", "status", "created_at"],
    "properties": {
        "_id": {
            "bsonType": "string"
        },
        "group_id": {
            "bsonType": "string"
        },
        "user_id": {
            "bsonType": "string"
        },
        "role": {
            "bsonType": "string",
            "enum": ["Organizer", "Member"]
        },
        "status": {
            "bsonType": "string",
            "enum": ["Active", "Left", "Removed"]
        },
        "created_at": {
            "bsonType": "date"
        }
    }
}

expenses_validator = {
    "bsonType": "object",
    "required": [
        "_id",
        "description",
        "total_amount",
        "created_at",
        "creator_id",
        "creditor_id",
        "group_id",
    ],
    "properties": {
        "_id": {
            "bsonType": "string"
        },
        "group_id": {
            "bsonType": "string"
        },
        "description": {
            "bsonType": "string",
            "minLength": 1,
            "maxLength": EXPENSE_DESCRIPTION_MAX
        },
        "total_amount": {
            "bsonType": "long",
            "minimum": 1,
            "maximum": EXPENSE_AMOUNT_MAX
        },
        "date": {
            "bsonType": "string",
            "pattern": "^\\d{4}-\\d{2}-\\d{2}$"
        },
        "creditor_id": {
            "bsonType": "string"
        },
        "participant_ids": {
            "bsonType": "array",
            "items": {
                "bsonType": "string"
            },
            "minItems": 1
        },
        "creator_id": {
            "bsonType": "string"
        },
        "created_at": {
            "bsonType": "date"
        },
        "locked": {
            "bsonType": "bool"
        }
    }
}

expense_shares_validator = {
    "bsonType": "object",
    "required": ["_id", "expense_id", "participant_id", "share_amount"],
    "properties": {
        "_id": {"bsonType": "string"},
        "expense_id": {"bsonType": "string"},
        "participant_id": {"bsonType": "string"},
        "share_amount": {"bsonType": "long", "minimum": 0, "maximum": EXPENSE_AMOUNT_MAX},
    },
}

repayment_obligations_validator = {
    "bsonType": "object",
    "required": [
        "_id",
        "expense_id",
        "debtor_id",
        "creditor_id",
        "share_amount",
        "status",
        "created_at",
    ],
    "properties": {
        "_id": {
            "bsonType": "string"
        },
        "expense_id": {
            "bsonType": "string"
        },
        "debtor_id": {
            "bsonType": "string"
        },
        "creditor_id": {
            "bsonType": "string"
        },
        "share_amount": {
            "bsonType": "long",
            "minimum": 0,
            "maximum": EXPENSE_AMOUNT_MAX
        },
        "status": {
            "bsonType": "string",
            "maxLength": 30,
            "enum": ["Outstanding", "Pending Confirmation", "Confirmed"]
        },
        "created_at": {
            "bsonType": "date"
        }
    }
}

repayment_reports_validator = {
    "bsonType": "object",
    "required": ["_id", "expense_id", "debtor_id", "created_at", "status"],
    "properties": {
        "_id": {
            "bsonType": "string"
        },
        "expense_id": {
            "bsonType": "string"
        },
        "debtor_id": {
            "bsonType": "string"
        },
        "created_at": {
            "bsonType": "date"
        },
        "decided_at": {
            "bsonType": "date"
        },
        "status": {
            "bsonType": "string",
            "maxLength": 20,
            "enum": ["Pending", "Confirmed", "Rejected"]
        },
        "rejection_reason": {
            "bsonType": "string",
            "maxLength": 200
        }
    }
}
