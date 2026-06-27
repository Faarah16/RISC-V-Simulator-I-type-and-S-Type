# parser.py
import isa_config

# IMMEDIATE VALUE BINARY CONVERSION
def convert_immediate_to_12bit(imm_value_str):
    # Parse the integer — could be base 10 or hex (0x...)
    if imm_value_str.strip().startswith("0x") or imm_value_str.strip().startswith("0X"):
        imm_as_int = int(imm_value_str.strip(), 16)
    else:
        imm_as_int = int(imm_value_str.strip())

    # Check it's within the signed 12-bit range
    if imm_as_int < -2048 or imm_as_int > 2047:
        raise ValueError(
            f"Immediate value {imm_as_int} is out of 12-bit signed range [-2048, 2047]."
        )

    # Convert to two's complement if negative
    twos_complement_masked = imm_as_int & 0xFFF

    # Convert to binary and zero-pad to exactly 12 bits
    raw_bits_str = bin(twos_complement_masked)[2:].zfill(12)

    return raw_bits_str


def convert_shamt_to_5bit(shamt_str):
    shamt_val = int(shamt_str.strip())
    if shamt_val < 0 or shamt_val > 31:
        raise ValueError(
            f"Shift amount {shamt_val} is out of range [0, 31]."
        )
    return bin(shamt_val)[2:].zfill(5)

# ASSEMBLY LINE TOKENIZER
def strip_comments_and_clean(raw_asm_line):
    # Chop off anything from '#' onwards (that's the comment delimiter)
    no_comment_line = raw_asm_line.split("#")[0]
    return no_comment_line.strip()


def tokenize_assembly_line(clean_asm_line):
    # First token is always the mnemonic (the instruction name)
    # Split on first whitespace to separate mnemonic from operands
    parts = clean_asm_line.split(None, 1)  # maxsplit=1 keeps operands together

    if len(parts) == 0:
        return []

    mnemonic = parts[0].upper()  # Normalize to uppercase for lookup

    if len(parts) == 1:
        # No operands — just a mnemonic (unusual but handle gracefully)
        return [mnemonic]

    operands_raw = parts[1]

    operands_normalized = operands_raw.replace("(", ",").replace(")", "")

    # Split on commas and clean each token
    token_list = [tok.strip().lower() for tok in operands_normalized.split(",")]

    # Remove any empty tokens that might result from weird spacing
    token_list = [t for t in token_list if t != ""]

    return [mnemonic] + token_list

# INSTRUCTION FORMAT ENCODERS
def encode_i_type_alu(mnemonic, token_list):
    if len(token_list) < 4:
        raise ValueError(f"Instruction '{mnemonic}' needs: rd, rs1, imm. Got: {token_list}")

    rd_name  = token_list[1]   # Destination register
    rs1_name = token_list[2]   # Source register
    imm_str  = token_list[3]   # Immediate value (decimal string)

    # Get binary representations
    rd_bits      = isa_config.get_register_bits(rd_name)   # 5 bits
    rs1_bits     = isa_config.get_register_bits(rs1_name)  # 5 bits
    imm_12bits   = convert_immediate_to_12bit(imm_str)     # 12 bits
    opcode_bits  = isa_config.instruction_opcode_map["I_TYPE_ALU"]  # 7 bits
    funct3_bits  = isa_config.alu_funct3_lookup[mnemonic]  # 3 bits

    # Pack everything: imm[11:0] | rs1 | funct3 | rd | opcode
    machine_code_32bit = imm_12bits + rs1_bits + funct3_bits + rd_bits + opcode_bits

    return machine_code_32bit


def encode_i_type_shift(mnemonic, token_list):
    if len(token_list) < 4:
        raise ValueError(f"Shift instruction '{mnemonic}' needs: rd, rs1, shamt. Got: {token_list}")

    rd_name   = token_list[1]
    rs1_name  = token_list[2]
    shamt_str = token_list[3]

    rd_bits     = isa_config.get_register_bits(rd_name)
    rs1_bits    = isa_config.get_register_bits(rs1_name)
    shamt_bits  = convert_shamt_to_5bit(shamt_str)        # 5 bits
    funct3_bits = isa_config.alu_funct3_lookup[mnemonic]  # 3 bits
    opcode_bits = isa_config.instruction_opcode_map["I_TYPE_ALU"]  # 7 bits
    if mnemonic == "SRAI":
        funct7_bits = "0100000"
    else:
        funct7_bits = "0000000"

    combined_imm_field = funct7_bits + shamt_bits   # 12 bits

    # Final layout: combined_imm | rs1 | funct3 | rd | opcode
    machine_code_32bit = combined_imm_field + rs1_bits + funct3_bits + rd_bits + opcode_bits

    return machine_code_32bit


def encode_i_type_load(mnemonic, token_list):
    if len(token_list) < 4:
        raise ValueError(f"Load instruction '{mnemonic}' needs: rd, imm(rs1). Got: {token_list}")

    rd_name  = token_list[1]
    imm_str  = token_list[2]  
    rs1_name = token_list[3]   

    rd_bits     = isa_config.get_register_bits(rd_name)
    rs1_bits    = isa_config.get_register_bits(rs1_name)
    imm_12bits  = convert_immediate_to_12bit(imm_str)
    funct3_bits = isa_config.load_funct3_lookup[mnemonic]
    opcode_bits = isa_config.instruction_opcode_map["I_TYPE_LOAD"]

    # Same I-type layout as ALU: imm[11:0] | rs1 | funct3 | rd | opcode
    machine_code_32bit = imm_12bits + rs1_bits + funct3_bits + rd_bits + opcode_bits

    return machine_code_32bit


def encode_s_type_store(mnemonic, token_list):
    if len(token_list) < 4:
        raise ValueError(f"Store instruction '{mnemonic}' needs: rs2, imm(rs1). Got: {token_list}")

    rs2_name = token_list[1]   # Source data register (what we're storing)
    imm_str  = token_list[2]   # Byte offset
    rs1_name = token_list[3]   # Base address register

    rs2_bits    = isa_config.get_register_bits(rs2_name)
    rs1_bits    = isa_config.get_register_bits(rs1_name)
    imm_12bits  = convert_immediate_to_12bit(imm_str)   # Full 12-bit two's complement
    funct3_bits = isa_config.store_funct3_lookup[mnemonic]
    opcode_bits = isa_config.instruction_opcode_map["S_TYPE_STORE"]

    # Now split the 12-bit immediate: upper 7 bits and lower 5 bits
    imm_upper_7bits = imm_12bits[0:7]    # imm[11:5] -> goes to bits [31:25]
    imm_lower_5bits = imm_12bits[7:12]   # imm[4:0]  -> goes to bits [11:7]

    # Pack S-type: imm[11:5] | rs2 | rs1 | funct3 | imm[4:0] | opcode
    machine_code_32bit = (imm_upper_7bits + rs2_bits + rs1_bits +
                          funct3_bits + imm_lower_5bits + opcode_bits)

    return machine_code_32bit
# MAIN ENTRY POINT FOR PARSING
SHIFT_MNEMONICS = {"SLLI", "SRLI", "SRAI"}
LOAD_MNEMONICS  = {"LB", "LH", "LW", "LBU", "LHU"}
STORE_MNEMONICS = {"SB", "SH", "SW"}
ALU_MNEMONICS   = {"ADDI", "SLTI", "SLTIU", "XORI", "ORI", "ANDI"}


def assemble_one_line(raw_asm_line):
    """
    Top-level function: takes a single raw assembly string,
    tokenizes it, and returns a 32-bit machine code binary string.

    Returns a tuple: (machine_code_str, log_info_dict)
    where log_info_dict has details useful for the execution console.

    Raises ValueError if the line is blank, a comment, or unrecognized.
    """
    #Clean the line
    clean_line = strip_comments_and_clean(raw_asm_line)

    if not clean_line:
        raise ValueError("Empty line or comment-only line — nothing to assemble.")

    #Tokenize
    token_list = tokenize_assembly_line(clean_line)

    if not token_list:
        raise ValueError("Could not tokenize line: " + raw_asm_line)

    mnemonic = token_list[0].upper()

    #Route to the correct encoder
    if mnemonic in ALU_MNEMONICS:
        machine_bits = encode_i_type_alu(mnemonic, token_list)
        instr_family = "I-Type ALU"

    elif mnemonic in SHIFT_MNEMONICS:
        machine_bits = encode_i_type_shift(mnemonic, token_list)
        instr_family = "I-Type Shift"

    elif mnemonic in LOAD_MNEMONICS:
        machine_bits = encode_i_type_load(mnemonic, token_list)
        instr_family = "I-Type Load"

    elif mnemonic in STORE_MNEMONICS:
        machine_bits = encode_s_type_store(mnemonic, token_list)
        instr_family = "S-Type Store"

    else:
        raise ValueError(
            f"Unknown instruction mnemonic: '{mnemonic}'. "
            f"Supported: {sorted(ALU_MNEMONICS | SHIFT_MNEMONICS | LOAD_MNEMONICS | STORE_MNEMONICS)}"
        )

    #output must always be exactly 32 bits
    if len(machine_bits) != 32:
        raise RuntimeError(
            f"INTERNAL BUG: Encoder produced {len(machine_bits)} bits instead of 32 "
            f"for instruction '{clean_line}'. Please report this."
        )
    encoding_log = {
        "original_asm"  : clean_line,
        "mnemonic"      : mnemonic,
        "family"        : instr_family,
        "tokens"        : token_list,
        "machine_code"  : machine_bits,
        "opcode_field"  : machine_bits[25:32],   # bits [6:0]
        "funct3_field"  : machine_bits[17:20],   # bits [14:12]
        "hex_repr"      : hex(int(machine_bits, 2)),
    }

    return machine_bits, encoding_log


def assemble_program(multiline_asm_text):
    all_machine_codes = []
    all_encoding_logs = []
    assembly_errors   = []

    raw_lines = multiline_asm_text.strip().split("\n")

    for line_idx, raw_line in enumerate(raw_lines):
        # Skip visibly blank lines and pure comment lines early
        cleaned = strip_comments_and_clean(raw_line)
        if not cleaned:
            continue

        try:
            mc_bits, enc_log = assemble_one_line(raw_line)
            enc_log["line_number"] = line_idx + 1
            all_machine_codes.append(mc_bits)
            all_encoding_logs.append(enc_log)

        except ValueError as parse_err:
            error_msg = f"Line {line_idx + 1} ('{raw_line.strip()}'): {parse_err}"
            assembly_errors.append(error_msg)

    return all_machine_codes, all_encoding_logs, assembly_errors
