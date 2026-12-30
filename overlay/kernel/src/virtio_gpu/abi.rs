//! DoglinkOS `/dev/virgl` v1 packet layout. All integers are little endian.

pub const MAGIC: [u8; 4] = *b"VGL1";
pub const DEVICE: &str = "/dev/virgl";
pub const HEADER: usize = 16;
pub const MAX_PAYLOAD: usize = 3072;
pub const MAX_PACKET: usize = HEADER + MAX_PAYLOAD;
pub const MAX_TEXTURE_EDGE: u32 = 256;
pub const MAX_BUFFER_BYTES: u32 = 65536;

pub const GET_CAPSET: u16 = 1;
pub const CREATE_CONTEXT: u16 = 2;
pub const DESTROY_CONTEXT: u16 = 3;
pub const CREATE_RESOURCE: u16 = 4;
pub const DESTROY_RESOURCE: u16 = 5;
pub const UPLOAD: u16 = 6;
pub const SUBMIT: u16 = 7;
pub const READBACK: u16 = 8;

pub const BGRA8_TEXTURE: u32 = 1;
pub const VERTEX_BUFFER: u32 = 2;

pub const OK: u16 = 0;
pub const INVALID: u16 = 1;
pub const STATE: u16 = 2;
pub const NO_SPACE: u16 = 3;
pub const HOST_REJECTED: u16 = 4;
pub const DEVICE_LOST: u16 = 5;
pub const NOT_FOUND: u16 = 6;

#[derive(Clone, Copy)]
pub struct Header {
    pub op: u16,
    pub status: u16,
    pub tag: u32,
    pub len: usize,
}

impl Header {
    pub fn encode(self, out: &mut [u8; HEADER]) {
        out[..4].copy_from_slice(&MAGIC);
        out[4..6].copy_from_slice(&self.op.to_le_bytes());
        out[6..8].copy_from_slice(&self.status.to_le_bytes());
        out[8..12].copy_from_slice(&self.tag.to_le_bytes());
        out[12..16].copy_from_slice(&(self.len as u32).to_le_bytes());
    }

    pub fn decode(bytes: &[u8]) -> Option<Self> {
        let head = bytes.get(..HEADER)?;
        if head[..4] != MAGIC {
            return None;
        }
        let len = u32::from_le_bytes(head[12..16].try_into().unwrap()) as usize;
        if len > MAX_PAYLOAD {
            return None;
        }
        Some(Self {
            op: u16::from_le_bytes(head[4..6].try_into().unwrap()),
            status: u16::from_le_bytes(head[6..8].try_into().unwrap()),
            tag: u32::from_le_bytes(head[8..12].try_into().unwrap()),
            len,
        })
    }
}
