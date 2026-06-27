# execution_engine.py
import isa_config
# CPU STATE

class RiscVCpuState:
    def __init__(self):
        self.reset_cpu()

    def reset_cpu(self):
        self.cpu_registers = [0] * 32
        self.data_memory = [0] * 1024
        self.program_counter = 0
        self.execution_log = []

        self._log("CPU reset to initial state. PC=0, all registers=0.")

    def _log(self, message):
        log_entry = f"[PC={self.program_counter:03d}] {message}"
        self.execution_log.append(log_entry)

    def read_register(self, reg_index):
        if reg_index == 0:
            return 0  # x0 is hardwired to zero — cannot be changed
        return self.cpu_registers[reg_index]

    def write_register(self, reg_index, value_to_write):
        if reg_index == 0:
            return  # x0 is hardwired to 0, writes are ignored in hardware too

        # Wrap to 32-bit two's complement range
        clamped_value = sign_extend_to_32bit(value_to_write & 0xFFFFFFFF, bit_width=32)
        self.cpu_registers[reg_index] = clamped_value

    def read_memory_byte(self, byte_address):
        """Reads a single byte from data_memory at the given address."""
        if byte_address < 0 or byte_address >= len(self.data_memory):
            raise IndexError(f"Memory read out of bounds: address {byte_address}")
        return self.data_memory[byte_address]

    def write_memory_byte(self, byte_address, byte_value):
        """Writes a single byte (0-255) to data_memory."""
        if byte_address < 0 or byte_address >= len(self.data_memory):
            raise IndexError(f"Memory write out of bounds: address {byte_address}")
        self.data_memory[byte_address] = byte_value & 0xFF  # Mask to 8 bits

# SIGN EXTENSION UTILITY

def sign_extend_to_32bit(raw_value, bit_width):
    # If the MSB (sign bit) of the field is 1, the number is negative
    sign_bit_mask = 1 << (bit_width - 1)

    if raw_value & sign_bit_mask:
        # It's negative: subtract 2^bit_width to get the negative value
        return raw_value - (1 << bit_width)
    else:
        # It's positive: return as-is
        return raw_value

# BINARY FIELD EXTRACTOR
def extract_bits(raw_32bit_str, high_bit, low_bit):
    # Convert from RISC-V bit indices to Python string indices
    # Bit 31 is at string index 0, bit 0 is at string index 31
    str_start = 31 - high_bit
    str_end   = 31 - low_bit + 1

    return raw_32bit_str[str_start : str_end]


def extract_bits_as_int(raw_32bit_str, high_bit, low_bit):
    field_str = extract_bits(raw_32bit_str, high_bit, low_bit)
    return int(field_str, 2)


# THE DECODE STAGE
def decode_instruction_fields(raw_32bit_str):
    decode_trace = []  # We'll collect step-by-step decoder notes here

    decode_trace.append(f"Raw 32-bit instruction: {raw_32bit_str}")

    # --- Step 1: Extract the opcode (bits [6:0]) ---
    opcode_bits = extract_bits(raw_32bit_str, 6, 0)
    decode_trace.append(f"  Sliced opcode [6:0]   = '{opcode_bits}'")

    # --- Step 2: Extract funct3 (bits [14:12]) ---
    funct3_bits = extract_bits(raw_32bit_str, 14, 12)
    decode_trace.append(f"  Sliced funct3 [14:12] = '{funct3_bits}'")

    # --- Step 3: Extract register fields ---
    rd_bits  = extract_bits(raw_32bit_str, 11, 7)    # bits [11:7]  -> rd
    rs1_bits = extract_bits(raw_32bit_str, 19, 15)   # bits [19:15] -> rs1
    rs2_bits = extract_bits(raw_32bit_str, 24, 20)   # bits [24:20] -> rs2 (S-type)

    rd_idx  = int(rd_bits, 2)
    rs1_idx = int(rs1_bits, 2)
    rs2_idx = int(rs2_bits, 2)

    decode_trace.append(f"  Sliced rd  [11:7]     = '{rd_bits}'  -> x{rd_idx}")
    decode_trace.append(f"  Sliced rs1 [19:15]    = '{rs1_bits}' -> x{rs1_idx}")

    # --- Step 4: Identify instruction family by opcode ---
    opcode_map = isa_config.instruction_opcode_map

    instr_name = "UNKNOWN"
    instr_type = "UNKNOWN"
    imm_signed = 0

    if opcode_bits == opcode_map["I_TYPE_ALU"]:
        # --- I-Type ALU or SHIFT ---
        # The full 12-bit immediate is bits [31:20]
        raw_imm_field = extract_bits_as_int(raw_32bit_str, 31, 20)

        # Check if it's a shift by looking at funct3
        if funct3_bits == "001":
            # It's SLLI — shift left logical
            instr_name = "SLLI"
            instr_type = "I_SHIFT"
            imm_signed = extract_bits_as_int(raw_32bit_str, 24, 20)  # shamt is bits [24:20]
            decode_trace.append(f"  funct3='001' -> SLLI | shamt = {imm_signed}")

        elif funct3_bits == "101":
            # Could be SRLI or SRAI — check bit [30]
            bit_30 = extract_bits(raw_32bit_str, 30, 30)
            decode_trace.append(f"  funct3='101', bit[30] = '{bit_30}' -> "
                                 f"{'SRAI' if bit_30 == '1' else 'SRLI'}")
            if bit_30 == "1":
                instr_name = "SRAI"
            else:
                instr_name = "SRLI"
            instr_type = "I_SHIFT"
            imm_signed = extract_bits_as_int(raw_32bit_str, 24, 20)  # shamt bits [24:20]
            decode_trace.append(f"  shamt = {imm_signed}")

        else:
            # Regular ALU I-type
            instr_type = "I_ALU"
            instr_name = isa_config.reverse_alu_funct3.get(funct3_bits, "UNKNOWN_ALU")
            imm_signed = sign_extend_to_32bit(raw_imm_field, 12)
            decode_trace.append(f"  I-Type ALU: funct3='{funct3_bits}' -> {instr_name}")
            decode_trace.append(f"  Immediate [31:20] = {raw_imm_field} -> sign-extended: {imm_signed}")

    elif opcode_bits == opcode_map["I_TYPE_LOAD"]:
        # --- I-Type Load ---
        instr_type = "I_LOAD"
        instr_name = isa_config.reverse_load_funct3.get(funct3_bits, "UNKNOWN_LOAD")
        raw_imm_field = extract_bits_as_int(raw_32bit_str, 31, 20)
        imm_signed = sign_extend_to_32bit(raw_imm_field, 12)
        decode_trace.append(f"  I-Type LOAD: funct3='{funct3_bits}' -> {instr_name}")
        decode_trace.append(f"  Byte offset [31:20] = {raw_imm_field} -> sign-extended: {imm_signed}")

    elif opcode_bits == opcode_map["S_TYPE_STORE"]:
        # --- S-Type Store ---
        # TRICKY: The 12-bit immediate is split!
        # Upper 7 bits are at positions [31:25], lower 5 bits at [11:7]
        instr_type = "S_STORE"
        instr_name = isa_config.reverse_store_funct3.get(funct3_bits, "UNKNOWN_STORE")

        imm_upper_7 = extract_bits_as_int(raw_32bit_str, 31, 25)  # imm[11:5]
        imm_lower_5 = extract_bits_as_int(raw_32bit_str, 11, 7)   # imm[4:0]

        # Reconstruct the full 12-bit immediate by shifting upper part left
        # and ORing in the lower part
        full_12bit_imm_raw = (imm_upper_7 << 5) | imm_lower_5
        imm_signed = sign_extend_to_32bit(full_12bit_imm_raw, 12)

        decode_trace.append(f"  S-Type STORE: funct3='{funct3_bits}' -> {instr_name}")
        decode_trace.append(f"  Sliced rs2 [24:20] = '{rs2_bits}' -> x{rs2_idx}")
        decode_trace.append(f"  Split imm: upper[31:25]={imm_upper_7}, lower[11:7]={imm_lower_5}")
        decode_trace.append(f"  Reconstructed imm = ({imm_upper_7} << 5) | {imm_lower_5} = {full_12bit_imm_raw} -> sign-extended: {imm_signed}")

    else:
        decode_trace.append(f"  ERROR: Unrecognized opcode '{opcode_bits}'")

    decoded_fields = {
        "opcode"     : opcode_bits,
        "funct3"     : funct3_bits,
        "rd_idx"     : rd_idx,
        "rs1_idx"    : rs1_idx,
        "rs2_idx"    : rs2_idx,
        "imm_signed" : imm_signed,
        "instr_type" : instr_type,
        "instr_name" : instr_name,
        "decode_log" : decode_trace,
    }

    return decoded_fields

# THE EXECUTE STAGE
def execute_instruction(decoded_fields, cpu_state):
    """
    Executes one decoded RISC-V instruction, updating cpu_state in place.
    Returns a string describing what happened (for the execution console).
    """
    itype    = decoded_fields["instr_type"]
    iname    = decoded_fields["instr_name"]
    rd_idx   = decoded_fields["rd_idx"]
    rs1_idx  = decoded_fields["rs1_idx"]
    rs2_idx  = decoded_fields["rs2_idx"]
    imm_val  = decoded_fields["imm_signed"]

    # Read the source register values we'll need
    rs1_value = cpu_state.read_register(rs1_idx)
    rs2_value = cpu_state.read_register(rs2_idx)

    result_value = 0
    exec_description = ""

    # I-TYPE ALU OPERATIONS
    if itype == "I_ALU":

        if iname == "ADDI":
            result_value = rs1_value + imm_val
            exec_description = f"x{rd_idx} = x{rs1_idx}({rs1_value}) + {imm_val} = {result_value}"

        elif iname == "SLTI":
            # Signed less-than: result is 1 if rs1 < imm (signed), else 0
            result_value = 1 if rs1_value < imm_val else 0
            exec_description = f"x{rd_idx} = (x{rs1_idx}({rs1_value}) <_signed {imm_val}) = {result_value}"

        elif iname == "SLTIU":
            # Unsigned less-than: treat both as unsigned for comparison
            rs1_unsigned = rs1_value & 0xFFFFFFFF
            imm_unsigned = imm_val  & 0xFFFFFFFF
            result_value = 1 if rs1_unsigned < imm_unsigned else 0
            exec_description = f"x{rd_idx} = (x{rs1_idx}({rs1_unsigned}u) <_unsigned {imm_unsigned}u) = {result_value}"

        elif iname == "XORI":
            result_value = rs1_value ^ imm_val
            exec_description = f"x{rd_idx} = x{rs1_idx}({rs1_value}) XOR {imm_val} = {result_value}"

        elif iname == "ORI":
            result_value = rs1_value | imm_val
            exec_description = f"x{rd_idx} = x{rs1_idx}({rs1_value}) OR {imm_val} = {result_value}"

        elif iname == "ANDI":
            result_value = rs1_value & imm_val
            exec_description = f"x{rd_idx} = x{rs1_idx}({rs1_value}) AND {imm_val} = {result_value}"

        else:
            raise ValueError(f"Unhandled ALU instruction: {iname}")

        cpu_state.write_register(rd_idx, result_value)


    elif itype == "I_SHIFT":
        shamt = imm_val & 0x1F  # Shift amount is only the lower 5 bits

        if iname == "SLLI":
            # Shift Left Logical: fill with zeros on the right
            result_value = (rs1_value << shamt) & 0xFFFFFFFF
            exec_description = f"x{rd_idx} = x{rs1_idx}({rs1_value}) << {shamt} = {result_value}"

        elif iname == "SRLI":
            # Shift Right Logical: fill with zeros on the left (unsigned shift)
            rs1_unsigned = rs1_value & 0xFFFFFFFF
            result_value = rs1_unsigned >> shamt
            exec_description = f"x{rd_idx} = x{rs1_idx}({rs1_value}) >>_logical {shamt} = {result_value}"

        elif iname == "SRAI":
            # Shift Right Arithmetic: fill with the sign bit on the left
            # Python's >> on signed ints does this correctly already
            result_value = rs1_value >> shamt
            exec_description = f"x{rd_idx} = x{rs1_idx}({rs1_value}) >>_arith {shamt} = {result_value}"

        else:
            raise ValueError(f"Unhandled shift instruction: {iname}")

        cpu_state.write_register(rd_idx, result_value)

    elif itype == "I_LOAD":
        effective_address = rs1_value + imm_val
        exec_description_prefix = f"{iname}: addr = x{rs1_idx}({rs1_value}) + {imm_val} = {effective_address}"

        if iname == "LB":
            # Load 1 byte, sign-extend to 32 bits
            raw_byte = cpu_state.read_memory_byte(effective_address)
            result_value = sign_extend_to_32bit(raw_byte, 8)
            exec_description = f"{exec_description_prefix} | mem[{effective_address}]={raw_byte} -> sign-ext={result_value}"

        elif iname == "LBU":
            # Load 1 byte, zero-extend (no sign extension)
            result_value = cpu_state.read_memory_byte(effective_address)
            exec_description = f"{exec_description_prefix} | mem[{effective_address}]={result_value} (unsigned)"

        elif iname == "LH":
            # Load 2 bytes (halfword), sign-extend
            # RISC-V is little-endian: lower address holds less-significant byte
            low_byte  = cpu_state.read_memory_byte(effective_address)
            high_byte = cpu_state.read_memory_byte(effective_address + 1)
            raw_halfword = (high_byte << 8) | low_byte
            result_value = sign_extend_to_32bit(raw_halfword, 16)
            exec_description = (f"{exec_description_prefix} | bytes=[{low_byte},{high_byte}] "
                                 f"-> halfword={raw_halfword} -> sign-ext={result_value}")

        elif iname == "LHU":
            # Load 2 bytes (halfword), zero-extend
            low_byte  = cpu_state.read_memory_byte(effective_address)
            high_byte = cpu_state.read_memory_byte(effective_address + 1)
            result_value = (high_byte << 8) | low_byte
            exec_description = f"{exec_description_prefix} | bytes=[{low_byte},{high_byte}] -> {result_value} (unsigned)"

        elif iname == "LW":
            # Load 4 bytes (full word), little-endian
            byte0 = cpu_state.read_memory_byte(effective_address)       # LSB
            byte1 = cpu_state.read_memory_byte(effective_address + 1)
            byte2 = cpu_state.read_memory_byte(effective_address + 2)
            byte3 = cpu_state.read_memory_byte(effective_address + 3)   # MSB
            raw_word = (byte3 << 24) | (byte2 << 16) | (byte1 << 8) | byte0
            result_value = sign_extend_to_32bit(raw_word, 32)
            exec_description = (f"{exec_description_prefix} | bytes=[{byte0},{byte1},{byte2},{byte3}] "
                                 f"-> word={raw_word} -> {result_value}")

        else:
            raise ValueError(f"Unhandled load instruction: {iname}")

        cpu_state.write_register(rd_idx, result_value)

    elif itype == "S_STORE":
        effective_address = rs1_value + imm_val
        data_to_store = rs2_value  
        exec_description_prefix = (f"{iname}: addr = x{rs1_idx}({rs1_value}) + {imm_val} = {effective_address}"
                                    f" | data = x{rs2_idx}({data_to_store})")

        if iname == "SB":
            # Store lowest 8 bits of rs2
            byte_to_write = data_to_store & 0xFF
            cpu_state.write_memory_byte(effective_address, byte_to_write)
            exec_description = f"{exec_description_prefix} | stored byte {byte_to_write} -> mem[{effective_address}]"

        elif iname == "SH":
            # Store lowest 16 bits, little-endian
            low_byte  = data_to_store & 0xFF
            high_byte = (data_to_store >> 8) & 0xFF
            cpu_state.write_memory_byte(effective_address,     low_byte)
            cpu_state.write_memory_byte(effective_address + 1, high_byte)
            exec_description = (f"{exec_description_prefix} | stored halfword "
                                 f"[{low_byte},{high_byte}] -> mem[{effective_address}:{effective_address+1}]")

        elif iname == "SW":
            # Store all 32 bits, little-endian (byte 0 = LSB)
            b0 = data_to_store & 0xFF
            b1 = (data_to_store >> 8)  & 0xFF
            b2 = (data_to_store >> 16) & 0xFF
            b3 = (data_to_store >> 24) & 0xFF
            cpu_state.write_memory_byte(effective_address,     b0)
            cpu_state.write_memory_byte(effective_address + 1, b1)
            cpu_state.write_memory_byte(effective_address + 2, b2)
            cpu_state.write_memory_byte(effective_address + 3, b3)
            exec_description = (f"{exec_description_prefix} | stored word "
                                 f"[{b0},{b1},{b2},{b3}] -> mem[{effective_address}:{effective_address+3}]")

        else:
            raise ValueError(f"Unhandled store instruction: {iname}")

    else:
        raise ValueError(f"Cannot execute unknown instruction type: {itype} ({iname})")

    cpu_state._log(exec_description)
    return exec_description

# HIGH-LEVEL STEP RUNNER

def run_one_instruction(machine_code_str, cpu_state):
    try:
        # DECODE: Slice the bits and identify the instruction
        decoded = decode_instruction_fields(machine_code_str)

        # Log the decode step
        for decode_line in decoded["decode_log"]:
            cpu_state._log(decode_line)

        # EXECUTE: Perform the operation and update state
        exec_result = execute_instruction(decoded, cpu_state)

        # ADVANCE PC: Move to next instruction
        cpu_state.program_counter += 1

        return {
            "success"     : True,
            "decode_info" : decoded,
            "exec_result" : exec_result,
            "error_msg"   : None,
        }

    except Exception as runtime_err:
        cpu_state._log(f"EXECUTION ERROR: {runtime_err}")
        return {
            "success"     : False,
            "decode_info" : {},
            "exec_result" : "",
            "error_msg"   : str(runtime_err),
        }


def get_active_memory_cells(cpu_state, max_cells_to_show=64):
    active_cells = {}
    cells_found  = 0

    for addr_idx, cell_val in enumerate(cpu_state.data_memory):
        if cell_val != 0:
            active_cells[addr_idx] = cell_val
            cells_found += 1
            if cells_found >= max_cells_to_show:
                break

    return active_cells
