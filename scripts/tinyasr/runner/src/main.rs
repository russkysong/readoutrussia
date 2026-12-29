// tinyasr-run ASR_MODEL VAD_MODEL PARAGRAPH_MODEL THREADS < 16 kHz mono f32 > start, end, joins-previous flag, word
use std::io::Read;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let mut models = tinyasr::Models::load_file(&a[1], &a[2]).unwrap();
    models.set_para_file(Some(std::path::Path::new(&a[3]))).unwrap();
    models.set_threads(a[4].parse().unwrap());
    let mut t = tinyasr::Transcription::new(&models, "ru", tinyasr::DEFAULT_BEAM).unwrap();
    let print = |t: &mut tinyasr::Transcription| {
        while let Some(piece) = t.next() {
            for w in piece {
                println!("{:.2}\t{:.2}\t{}\t{}", w.start, w.end, w.join as u8, w.text.replace('\n', "\\n"));
            }
        }
    };
    let mut input = std::io::stdin().lock();
    let mut buf = vec![0u8; 16000 * 4 * 30];
    loop {
        let mut n = 0;
        while n < buf.len() {
            let k = input.read(&mut buf[n..]).unwrap();
            if k == 0 {
                break;
            }
            n += k;
        }
        if n == 0 {
            break;
        }
        let pcm: Vec<f32> = buf[..n].chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])).collect();
        t.push(&pcm);
        print(&mut t);
    }
    t.finish();
    print(&mut t);
}
