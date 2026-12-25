/*
 * Prints the vectors in tests/unit/numpress_vectors_test.py, encoded by the
 * MS-Numpress reference implementation. Never run by the test suite.
 *
 *   git clone https://github.com/ms-numpress/ms-numpress.git
 *   git -C ms-numpress checkout 61acddbce26db586d1cf4e873f2acf225c9d8526
 *   c++ -std=c++11 -Ims-numpress/src/main/cpp \
 *       ms-numpress/src/main/cpp/MSNumpress.cpp \
 *       scripts/numpress_reference_vectors.cpp -o vectors && ./vectors
 */
#include <cstdio>
#include <vector>

#include "MSNumpress.hpp"

using namespace ms::numpress::MSNumpress;
typedef std::vector<double> Values;
typedef std::vector<unsigned char> Bytes;

static void show(const char *name, double fixedPoint, const Bytes &bytes) {
    printf("%-15s ", name);
    if (fixedPoint > 0) printf("fixed point %-9.0f ", fixedPoint);
    for (size_t i = 0; i < bytes.size(); i++) printf("%02x", bytes[i]);
    printf("\n");
}

int main() {
    // Inputs of the reference implementation's own tests
    // (MSNumpressTest.cpp and test_pymsnumpress.py).
    const Values one = {100.0};
    const Values integers = {100, 101, 102, 103};
    const Values four = {100.0, 200.0, 300.00005, 400.0001};
    const Values drop = {100.0, 200.0, 300.00005, 0.0001};
    const Values seven = {100.0,    200.0,    300.00005, 400.0001,
                          450.0001, 455.0001, 700.0001};
    // The near-zero values of encodeDecodePic5 and encodeDecodeSlof5, plus the
    // largest value their random data can hold.
    const Values nearZero = {0.0, 0.0001, 0.0002, 999999.0};
    Bytes bytes;

    encodeLinear(one, bytes, 1e5);
    show("linear one", 1e5, bytes);
    encodeLinear(integers, bytes, 1e5);
    show("linear integers", 1e5, bytes);
    const double linear = optimalLinearFixedPoint(&integers[0], integers.size());
    encodeLinear(integers, bytes, linear);
    show("linear integers", linear, bytes);
    encodeLinear(four, bytes, 1e5);
    show("linear four", 1e5, bytes);
    encodeLinear(drop, bytes, 1e5);
    show("linear drop", 1e5, bytes);
    const double fixedPoints[] = {5, 500, 5e4, 5e5, 5e6};
    for (double fixedPoint : fixedPoints) {
        encodeLinear(seven, bytes, fixedPoint);
        show("linear seven", fixedPoint, bytes);
    }

    encodePic(integers, bytes);
    show("pic integers", 0, bytes);
    encodePic(nearZero, bytes);
    show("pic near zero", 0, bytes);

    encodeSlof(four, bytes, 10000);
    show("slof four", 10000, bytes);
    const double slof = optimalSlofFixedPoint(&nearZero[0], nearZero.size());
    encodeSlof(nearZero, bytes, slof);
    show("slof near zero", slof, bytes);
    return 0;
}
