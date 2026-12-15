/* A successful exec acknowledges the private challenge through inherited pipes. */
#include <stdio.h>
int main(void)
{
    int byte;
    while ((byte = getchar()) != EOF) {
        if (putchar(byte) == EOF) {
            return 1;
        }
    }
    return ferror(stdin) || fflush(stdout) == EOF;
}
