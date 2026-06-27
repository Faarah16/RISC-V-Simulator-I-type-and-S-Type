# isa_config.py


instruction_opcode_map = {
    # I-Type ALU operations (ADDI, SLTI, SLTIU, XORI, ORI, ANDI, SLLI, SRLI, SRAI)
    "I_TYPE_ALU"   : "0010011",
    # I-Type Load operations (LB, LH, LW, LBU, LHU)
    "I_TYPE_LOAD"  : "0000011",
    # S-Type Store operations (SB, SH, SW)
    "S_TYPE_STORE" : "0100011",
}

# (opcode = 0010011)
alu_funct3_lookup = {
    "ADDI"  : "000",   # Add immediate
    "SLTI"  : "010",   # Set less than immediate (signed)
    "SLTIU" : "011",   # Set less than immediate (unsigned)
    "XORI"  : "100",   # Bitwise XOR with immediate
    "ORI"   : "110",   # Bitwise OR with immediate
    "ANDI"  : "111",   # Bitwise AND with immediate
    "SLLI"  : "001",   # Shift left logical immediate
    "SRLI"  : "101",   # Shift right logical immediate (bit30=0 differentiates)
    "SRAI"  : "101",   # Shift right arithmetic immediate (same funct3 as SRLI!) # NOTE: SRAI is told apart from SRLI by bit[30] of the instruction
}


# (opcode = 0000011)
load_funct3_lookup = {
    "LB"  : "000",   # Load Byte (sign-extended)
    "LH"  : "001",   # Load Halfword (sign-extended)
    "LW"  : "010",   # Load Word (full 32-bit)
    "LBU" : "100",   # Load Byte Unsigned (zero-extended)
    "LHU" : "101",   # Load Halfword Unsigned (zero-extended)
}

# funct3 codes for Store instructions
# (opcode = 0100011)
store_funct3_lookup = {
    "SB" : "000",   # Store Byte (write lowest 8 bits)
    "SH" : "001",   # Store Halfword (write lowest 16 bits)
    "SW" : "010",   # Store Word (write full 32 bits)
}


# -------------------------------------------------------
# REVERSE LOOKUP MAPS
reverse_alu_funct3 = {val: key for key, val in alu_funct3_lookup.items()
                      if key != "SRAI"}

reverse_load_funct3 = {val: key for key, val in load_funct3_lookup.items()}

reverse_store_funct3 = {val: key for key, val in store_funct3_lookup.items()}


# -------------------------------------------------------
# REGISTER FILE MAP
cpu_register_binary_map = {
    f"x{reg_num}": bin(reg_num)[2:].zfill(5)
    for reg_num in range(32)
}

abi_alias_to_xreg = {
    "zero" : "x0",   # Always 0
    "ra"   : "x1",   # Return address
    "sp"   : "x2",   # Stack pointer
    "gp"   : "x3",   # Global pointer
    "tp"   : "x4",   # Thread pointer
    "t0"   : "x5",   # Temporaries
    "t1"   : "x6",
    "t2"   : "x7",
    "s0"   : "x8",   # Saved registers / frame pointer
    "fp"   : "x8",   # fp is another alias for s0/x8
    "s1"   : "x9",
    "a0"   : "x10",  # Function arguments / return values
    "a1"   : "x11",
    "a2"   : "x12",
    "a3"   : "x13",
    "a4"   : "x14",
    "a5"   : "x15",
    "a6"   : "x16",
    "a7"   : "x17",
    "s2"   : "x18",  # Saved registers (callee-saved)
    "s3"   : "x19",
    "s4"   : "x20",
    "s5"   : "x21",
    "s6"   : "x22",
    "s7"   : "x23",
    "s8"   : "x24",
    "s9"   : "x25",
    "s10"  : "x26",
    "s11"  : "x27",
    "t3"   : "x28",  # More temporaries
    "t4"   : "x29",
    "t5"   : "x30",
    "t6"   : "x31",
}


def resolve_register_name(raw_token):
    
    cleaned = raw_token.strip().lower()

    # If they typed something like x0..x31 directly, we're done
    if cleaned in cpu_register_binary_map:
        return cleaned

    # Otherwise, try to resolve from the ABI alias table
    if cleaned in abi_alias_to_xreg:
        return abi_alias_to_xreg[cleaned]

    # If neither matched, the user typed something invalid
    raise ValueError(f"Unknown register token: '{raw_token}'. "
                     f"Expected xN (x0-x31) or ABI name (sp, ra, a0, etc.)")


def get_register_bits(reg_name_token):
    canonical = resolve_register_name(reg_name_token)
    return cpu_register_binary_map[canonical]
