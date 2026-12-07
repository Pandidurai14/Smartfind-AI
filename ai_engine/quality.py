import cv2
import numpy as np


def sharpness_score(img):
    """
    Compute Laplacian variance to measure image sharpness.
    Higher values indicate sharper images.
    
    Args:
        img: BGR or grayscale image (numpy array)
        
    Returns:
        float: Laplacian variance (sharpness score)
    """
    # Resize to standard size for consistent measurements
    resized = cv2.resize(img, (128, 256))
    
    # Convert to grayscale if needed
    if len(resized.shape) == 3:
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    else:
        gray = resized
    
    # Compute Laplacian and its variance
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    variance = laplacian.var()
    
    return variance


def is_sharp(img, threshold=100.0):
    """
    Check if an image is sharp enough for face recognition.
    
    Args:
        img: BGR or grayscale image (numpy array)
        threshold: Minimum Laplacian variance for sharp images
                  - Lower values (50-100): Accept more blurry images
                  - Higher values (150-200): Require very sharp images
                  - Default 100: Balanced threshold for face recognition
        
    Returns:
        bool: True if image is sharp enough, False if too blurry
    """
    variance = sharpness_score(img)
    return variance >= threshold
