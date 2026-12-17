/**
 * Client-Side Image Compression Utility
 * Resizes and compresses image files directly in the browser before upload.
 * Reduces 5MB-10MB camera photos to ~100KB-200KB in milliseconds.
 */

export const compressImage = (file, options = {}) => {
  return new Promise((resolve, reject) => {
    if (!file || !file.type.startsWith('image/')) {
      resolve(file); // Return untouched if not an image
      return;
    }

    // Default compression settings
    const maxWidth = options.maxWidth || 1200;
    const maxHeight = options.maxHeight || 1200;
    const quality = options.quality !== undefined ? options.quality : 0.82;

    const originalSize = file.size;

    // If file is already very small (< 150 KB), skip compression
    if (originalSize < 150 * 1024) {
      resolve({ file, originalSize, compressedSize: originalSize, compressed: false });
      return;
    }

    const reader = new FileReader();
    reader.readAsDataURL(file);

    reader.onload = (event) => {
      const img = new Image();
      img.src = event.target.result;

      img.onload = () => {
        let { width, height } = img;

        // Calculate proportional scale
        if (width > height) {
          if (width > maxWidth) {
            height = Math.round((height * maxWidth) / width);
            width = maxWidth;
          }
        } else {
          if (height > maxHeight) {
            width = Math.round((width * maxHeight) / height);
            height = maxHeight;
          }
        }

        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;

        const ctx = canvas.getContext('2d');
        // Use smooth bilinear interpolation
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';
        ctx.drawImage(img, 0, 0, width, height);

        // Prefer WebP if supported, fallback to JPEG
        const outputMimeType = canvas.toDataURL('image/webp').indexOf('data:image/webp') === 0 
          ? 'image/webp' 
          : 'image/jpeg';

        canvas.toBlob(
          (blob) => {
            if (!blob) {
              resolve({ file, originalSize, compressedSize: originalSize, compressed: false });
              return;
            }

            // Create new File with matching extension
            const ext = outputMimeType === 'image/webp' ? '.webp' : '.jpg';
            const baseName = file.name.replace(/\.[^/.]+$/, '');
            const compressedFile = new File([blob], `${baseName}${ext}`, {
              type: outputMimeType,
              lastModified: Date.now(),
            });

            resolve({
              file: compressedFile,
              originalSize,
              compressedSize: compressedFile.size,
              ratio: Math.round(((originalSize - compressedFile.size) / originalSize) * 100),
              compressed: true,
            });
          },
          outputMimeType,
          quality
        );
      };

      img.onerror = () => {
        resolve({ file, originalSize, compressedSize: originalSize, compressed: false });
      };
    };

    reader.onerror = () => {
      resolve({ file, originalSize, compressedSize: originalSize, compressed: false });
    };
  });
};

/**
 * Format bytes to readable string (e.g. 2.4 MB, 140 KB)
 */
export const formatFileSize = (bytes) => {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
};
