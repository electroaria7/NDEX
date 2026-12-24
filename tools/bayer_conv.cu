// NDEX Bayer denoiser. FP32 NCHW, stride 1, zero padding, OIHW weights.
// Build the portable driver input with tools/build_cuda.py.
extern "C" __global__ void ndex_conv(const float* src, const float* weight,
                                      const float* bias, float* dst,
                                      int size, int channels, int relu) {
    const int x = blockIdx.x * blockDim.x + threadIdx.x;
    const int y = blockIdx.y * blockDim.y + threadIdx.y;
    const int out = blockIdx.z;
    if (x >= size || y >= size) return;
    float sum = bias[out];
    for (int c = 0; c < channels; ++c) {
        const float* w = weight + (out * channels + c) * 9;
        #pragma unroll
        for (int j = 0; j < 3; ++j) {
            const int row = y + j - 1;
            if (row < 0 || row >= size) continue;
            #pragma unroll
            for (int i = 0; i < 3; ++i) {
                const int col = x + i - 1;
                if (col >= 0 && col < size)
                    sum += src[(c * size + row) * size + col] * w[j * 3 + i];
            }
        }
    }
    dst[(out * size + y) * size + x] = (relu && sum < 0.f) ? 0.f : sum;
}
