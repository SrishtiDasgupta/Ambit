#ifndef AMBIT_FILESYSTEM_DEVICE_IDENTITY_V01_H
#define AMBIT_FILESYSTEM_DEVICE_IDENTITY_V01_H

/* super_block.s_dev is an internal kernel dev_t, not stat(2)'s encoded value.
 * Linux include/linux/kdev_t.h defines MINORBITS=20 and MKDEV accordingly.
 * Emit the major/minor pair so consumers never compare unlike encodings.
 */
static inline unsigned int ambit_filesystem_device_major_v01(unsigned int device)
{
    return device >> 20U;
}

static inline unsigned int ambit_filesystem_device_minor_v01(unsigned int device)
{
    return device & ((1U << 20U) - 1U);
}

#endif
