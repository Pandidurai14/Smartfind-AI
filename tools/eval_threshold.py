"""
Threshold Evaluation Tool for Face Recognition

Usage:
    python tools/eval_threshold.py <genuine_folder> <impostor_folder>

Arguments:
    genuine_folder:  Folder with multiple images of the TARGET PERSON
    impostor_folder: Folder with images of DIFFERENT PEOPLE (not the target)

Output:
    - Min/Mean/Max cosine similarity for genuine pairs
    - Min/Mean/Max cosine similarity for impostor pairs
    - Suggested threshold based on the gap between groups
    - ROC-style statistics (if there's clear separation)

Example:
    python tools/eval_threshold.py data/target_photos data/other_people
"""

import os
import sys
import cv2
import numpy as np
from pathlib import Path

# Add parent directory to path so we can import from ai_engine
sys.path.insert(0, str(Path(__file__).parent.parent))

from ai_engine.face_engine import FaceEngine


def load_embeddings(folder_path, face_engine):
    """Load all face embeddings from images in a folder."""
    embeddings = []
    file_names = []
    
    supported_exts = {'.jpg', '.jpeg', '.png', '.bmp'}
    image_files = [
        f for f in os.listdir(folder_path)
        if os.path.splitext(f.lower())[1] in supported_exts
    ]
    
    print(f"  Loading {len(image_files)} images...")
    
    for fname in image_files:
        fpath = os.path.join(folder_path, fname)
        img = cv2.imread(fpath)
        
        if img is None:
            print(f"  ⚠ Could not read: {fname}")
            continue
        
        emb = face_engine.get_embedding(img)
        
        if emb is None:
            print(f"  ⚠ No face found: {fname}")
            continue
        
        embeddings.append(emb)
        file_names.append(fname)
    
    print(f"  ✓ Extracted {len(embeddings)} embeddings")
    return embeddings, file_names


def compute_cosine_similarity(emb1, emb2):
    """Compute cosine similarity between two embeddings (0-1 range)."""
    return np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))


def compute_all_pairs(embeddings):
    """Compute all pairwise cosine similarities within a set of embeddings."""
    similarities = []
    n = len(embeddings)
    
    for i in range(n):
        for j in range(i + 1, n):
            sim = compute_cosine_similarity(embeddings[i], embeddings[j])
            similarities.append(sim)
    
    return similarities


def compute_cross_pairs(genuine_embeddings, impostor_embeddings):
    """Compute cosine similarities between genuine and impostor embeddings."""
    similarities = []
    
    for gen_emb in genuine_embeddings:
        for imp_emb in impostor_embeddings:
            sim = compute_cosine_similarity(gen_emb, imp_emb)
            similarities.append(sim)
    
    return similarities


def print_statistics(name, similarities):
    """Print min/mean/max statistics for a set of similarities."""
    if not similarities:
        print(f"  {name}: No pairs to compare")
        return None, None, None
    
    arr = np.array(similarities)
    min_val = arr.min()
    mean_val = arr.mean()
    max_val = arr.max()
    
    print(f"  {name}:")
    print(f"    Min:  {min_val:.4f}")
    print(f"    Mean: {mean_val:.4f}")
    print(f"    Max:  {max_val:.4f}")
    print(f"    Count: {len(similarities)} pairs")
    
    return min_val, mean_val, max_val


def suggest_threshold(genuine_sims, impostor_sims):
    """Suggest a threshold based on the genuine and impostor distributions."""
    if not genuine_sims or not impostor_sims:
        print("\n⚠ Cannot suggest threshold: insufficient data")
        return
    
    gen_arr = np.array(genuine_sims)
    imp_arr = np.array(impostor_sims)
    
    gen_min = gen_arr.min()
    gen_mean = gen_arr.mean()
    imp_max = imp_arr.max()
    imp_mean = imp_arr.mean()
    
    # Check for overlap
    if gen_min > imp_max:
        # Perfect separation
        suggested = (gen_min + imp_max) / 2
        print(f"\n✓ Perfect separation! No overlap between genuine and impostor.")
        print(f"  Genuine range: [{gen_min:.4f}, {gen_arr.max():.4f}]")
        print(f"  Impostor range: [{imp_arr.min():.4f}, {imp_max:.4f}]")
        print(f"\n✅ SUGGESTED THRESHOLD: {suggested:.4f}")
        print(f"   (Midpoint between genuine min and impostor max)")
    else:
        # Overlap exists
        gap = gen_mean - imp_mean
        suggested = imp_mean + gap * 0.7  # Conservative: closer to impostor mean
        
        print(f"\n⚠ Overlap detected between genuine and impostor distributions.")
        print(f"  Genuine range: [{gen_min:.4f}, {gen_arr.max():.4f}]")
        print(f"  Impostor range: [{imp_arr.min():.4f}, {imp_max:.4f}]")
        print(f"  Gap between means: {gap:.4f}")
        
        if gap < 0.05:
            print(f"\n❌ WARNING: Very small gap ({gap:.4f})! Dataset may not be suitable.")
            print(f"   Consider collecting more diverse genuine/impostor samples.")
        
        print(f"\n✅ SUGGESTED THRESHOLD: {suggested:.4f}")
        print(f"   (Conservative: 70% of gap from impostor mean)")
        
        # Count overlapping pairs
        overlap_count = np.sum(imp_arr >= gen_min)
        print(f"\n  Overlapping impostor pairs: {overlap_count}/{len(impostor_sims)} ({overlap_count/len(impostor_sims)*100:.1f}%)")
    
    # Additional recommendations
    print(f"\n📊 THRESHOLD RECOMMENDATIONS:")
    print(f"  - Conservative (fewer false accepts): {suggested + 0.05:.4f}")
    print(f"  - Balanced (recommended):             {suggested:.4f}")
    print(f"  - Permissive (fewer false rejects):   {suggested - 0.05:.4f}")
    
    print(f"\n💡 TO USE THIS THRESHOLD:")
    print(f"  Edit config.py and set:")
    print(f"    FACE_MATCH_THRESHOLD = {suggested:.2f}")


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    
    genuine_folder = sys.argv[1]
    impostor_folder = sys.argv[2]
    
    # Validate folders
    if not os.path.isdir(genuine_folder):
        print(f"❌ Genuine folder not found: {genuine_folder}")
        sys.exit(1)
    
    if not os.path.isdir(impostor_folder):
        print(f"❌ Impostor folder not found: {impostor_folder}")
        sys.exit(1)
    
    print("=" * 70)
    print("FACE RECOGNITION THRESHOLD EVALUATION")
    print("=" * 70)
    
    # Load face engine
    print("\n[1/4] Loading ArcFace model...")
    face_engine = FaceEngine()
    
    # Load genuine embeddings
    print(f"\n[2/4] Loading GENUINE images from: {genuine_folder}")
    genuine_embeddings, genuine_files = load_embeddings(genuine_folder, face_engine)
    
    if len(genuine_embeddings) < 2:
        print(f"❌ Need at least 2 genuine images with detected faces. Found: {len(genuine_embeddings)}")
        sys.exit(1)
    
    # Load impostor embeddings
    print(f"\n[3/4] Loading IMPOSTOR images from: {impostor_folder}")
    impostor_embeddings, impostor_files = load_embeddings(impostor_folder, face_engine)
    
    if len(impostor_embeddings) < 1:
        print(f"❌ Need at least 1 impostor image with detected face. Found: {len(impostor_embeddings)}")
        sys.exit(1)
    
    # Compute similarities
    print(f"\n[4/4] Computing similarities...")
    print(f"  Genuine pairs: {len(genuine_embeddings) * (len(genuine_embeddings) - 1) // 2}")
    print(f"  Cross pairs: {len(genuine_embeddings) * len(impostor_embeddings)}")
    
    genuine_sims = compute_all_pairs(genuine_embeddings)
    impostor_sims = compute_cross_pairs(genuine_embeddings, impostor_embeddings)
    
    # Print statistics
    print("\n" + "=" * 70)
    print("RESULTS")
    print("=" * 70)
    
    print("\n📈 GENUINE PAIRS (target person vs target person):")
    print_statistics("Genuine", genuine_sims)
    
    print("\n📉 IMPOSTOR PAIRS (target person vs other people):")
    print_statistics("Impostor", impostor_sims)
    
    # Suggest threshold
    suggest_threshold(genuine_sims, impostor_sims)
    
    print("\n" + "=" * 70)


if __name__ == "__main__":
    main()
