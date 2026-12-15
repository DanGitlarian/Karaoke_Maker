import json

def convert_vocal_chunks_to_timestamps(vocal_chunks_json: dict) -> str:
    output_lines = []
    lines_data = vocal_chunks_json.get("lines", [])
    
    for line_entry in lines_data:
        words_data = line_entry.get("words", [])
        formatted_words = []
        
        for w in words_data:
            word = w.get("word", "").strip()
            
            # Format start and end timestamps rounded to 3 decimal places if present
            start_val = w.get("start")
            end_val = w.get("end")
            
            s_str = f"{start_val:.3f}".rstrip('0').rstrip('.') if start_val is not None else ""
            e_str = f"{end_val:.3f}".rstrip('0').rstrip('.') if end_val is not None else ""
            
            formatted_words.append(f"{word}({s_str})({e_str})")
            
        if formatted_words:
            output_lines.append(" ".join(formatted_words) + "nl")
        else:
            output_lines.append("")
            
    return "\n".join(output_lines) + "\n"