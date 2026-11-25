import Testing
@testable import PeekCore

@Suite struct ImageTransformTests {
    @Test func exifValuesRoundTrip() {
        for value in 1...8 {
            #expect(ImageTransform(exifOrientation: value).exifOrientation == value)
        }
        #expect(ImageTransform(exifOrientation: 0) == .identity)
        #expect(ImageTransform(exifOrientation: 9) == .identity)
    }

    @Test func userOperationsMatchExifValues() {
        let id = ImageTransform.identity
        #expect(id.rotatedClockwise().exifOrientation == 6)
        #expect(id.rotatedCounterclockwise().exifOrientation == 8)
        #expect(id.rotatedClockwise().rotatedClockwise().exifOrientation == 3)
        #expect(id.flippedHorizontally().exifOrientation == 2)
        #expect(id.flippedVertically().exifOrientation == 4)
        #expect(id.rotatedClockwise().flippedHorizontally().exifOrientation == 5)
        #expect(id.rotatedClockwise().flippedVertically().exifOrientation == 7)
        #expect(id.rotatedClockwise().rotatedCounterclockwise().isIdentity)
        #expect(id.flippedHorizontally().flippedHorizontally().isIdentity)
    }

    @Test func swapsDimensionsOnQuarterTurns() {
        #expect(ImageTransform(exifOrientation: 6).swapsDimensions)
        #expect(ImageTransform(exifOrientation: 5).swapsDimensions)
        #expect(!ImageTransform(exifOrientation: 3).swapsDimensions)
    }

    @Test func appliedComposesWithTheExistingOrientation() {
        let six = ImageTransform(exifOrientation: 6)
        #expect(ImageTransform.identity.rotatedCounterclockwise().applied(to: six).isIdentity)
        #expect(ImageTransform.identity.rotatedClockwise().applied(to: six).exifOrientation == 3)
        #expect(ImageTransform.identity.flippedHorizontally().applied(to: six).exifOrientation == 5)
        // 合成结果必须与直接在 six 上依次操作一致。
        #expect(ImageTransform.identity.flippedVertically().applied(to: six) == six.flippedVertically())
        #expect(ImageTransform.identity.applied(to: six) == six)
    }

    @Test func clockwiseRotationMovesLeftToTop() throws {
        // 2×1：左红右蓝。顺时针转 90° 后变成 1×2，红在上。
        let image = makeImage(width: 2, height: 1, pixels: [.red, .blue])
        let rotated = try #require(ImageTransform.identity.rotatedClockwise().apply(to: image))
        #expect(rotated.width == 1 && rotated.height == 2)
        #expect(readPixels(rotated) == [.red, .blue])
    }

    @Test func counterclockwiseRotationMovesLeftToBottom() throws {
        let image = makeImage(width: 2, height: 1, pixels: [.red, .blue])
        let rotated = try #require(ImageTransform.identity.rotatedCounterclockwise().apply(to: image))
        #expect(readPixels(rotated) == [.blue, .red])
    }

    @Test func horizontalFlipSwapsLeftAndRight() throws {
        let image = makeImage(width: 2, height: 1, pixels: [.red, .blue])
        let flipped = try #require(ImageTransform.identity.flippedHorizontally().apply(to: image))
        #expect(readPixels(flipped) == [.blue, .red])
    }

    @Test func verticalFlipSwapsTopAndBottom() throws {
        let image = makeImage(width: 1, height: 2, pixels: [.red, .blue])
        let flipped = try #require(ImageTransform.identity.flippedVertically().apply(to: image))
        #expect(readPixels(flipped) == [.blue, .red])
    }

    @Test func exifFiveTransposes() throws {
        // EXIF 5 是沿主对角线转置：2×1 [红 蓝] → 1×2，红在上、蓝在下。
        let image = makeImage(width: 2, height: 1, pixels: [.red, .blue])
        let out = try #require(ImageTransform(exifOrientation: 5).apply(to: image))
        #expect(out.width == 1 && out.height == 2)
        #expect(readPixels(out) == [.red, .blue])
    }
}
